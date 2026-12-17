package com.johnnychess.app

import android.animation.ObjectAnimator
import android.annotation.SuppressLint
import android.graphics.Color
import android.graphics.Typeface
import android.graphics.drawable.GradientDrawable
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.os.SystemClock
import android.provider.OpenableColumns
import android.util.TypedValue
import android.view.Gravity
import android.view.View
import android.view.WindowInsets
import android.view.WindowInsetsController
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
import java.util.zip.ZipInputStream
import kotlin.concurrent.thread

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
    private lateinit var explainText: TextView
    private lateinit var progressBar: ProgressBar
    private lateinit var percentText: TextView
    private lateinit var actionBox: LinearLayout

    private lateinit var workspaceDir: File
    private lateinit var tarMarkerFile: File
    private lateinit var codeVerFile: File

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
            webChromeClient = WebChromeClient()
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
        val inner = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            gravity = Gravity.CENTER_HORIZONTAL
            setPadding(dp(22), dp(38), dp(22), dp(32))
        }

        val badge = TextView(this).apply {
            text = "♟  JOHNNY CHESS  •  ONE-TIME SETUP"
            setTextColor(Color.parseColor("#F0C15C"))
            textSize = 12.5f
            setTypeface(Typeface.DEFAULT_BOLD)
            setPadding(dp(14), dp(6), dp(14), dp(6))
            background = roundedBox("#24221D", "#4A412C", 99)
        }
        inner.addView(badge)

        titleText = TextView(this).apply {
            text = "Setting Up Johnny Chess"
            setTextColor(Color.parseColor("#FFFFFF"))
            textSize = 22f
            setTypeface(Typeface.DEFAULT_BOLD)
            gravity = Gravity.CENTER
            setPadding(0, dp(18), 0, dp(6))
        }
        inner.addView(titleText)

        statusText = TextView(this).apply {
            text = "Preparing Stockfish ARM64 & Puzzles..."
            setTextColor(Color.parseColor("#81B64C"))
            textSize = 13.5f
            setTypeface(Typeface.DEFAULT_BOLD)
            gravity = Gravity.CENTER
            setPadding(0, 0, 0, dp(18))
        }
        inner.addView(statusText)

        val card = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            background = roundedBox("#1F1E1A", "#38352E", 14)
            setPadding(dp(16), dp(16), dp(16), dp(16))
        }
        val cardLp = LinearLayout.LayoutParams(
            LinearLayout.LayoutParams.MATCH_PARENT,
            LinearLayout.LayoutParams.WRAP_CONTENT
        )
        cardLp.bottomMargin = dp(16)
        card.layoutParams = cardLp

        progressBar = ProgressBar(this, null, android.R.attr.progressBarStyleHorizontal).apply {
            max = 100
            progress = 5
            isIndeterminate = false
            progressDrawable.setColorFilter(
                Color.parseColor("#81B64C"),
                android.graphics.PorterDuff.Mode.SRC_IN
            )
        }
        card.addView(progressBar, LinearLayout.LayoutParams(
            LinearLayout.LayoutParams.MATCH_PARENT, dp(12)
        ))

        percentText = TextView(this).apply {
            text = "5%"
            setTextColor(Color.parseColor("#F0C15C"))
            textSize = 15f
            setTypeface(Typeface.DEFAULT_BOLD)
            gravity = Gravity.END
            setPadding(0, dp(8), 0, dp(4))
        }
        card.addView(percentText)

        detailText = TextView(this).apply {
            text = "Initializing offline files..."
            setTextColor(Color.parseColor("#C7CCD4"))
            textSize = 12f
        }
        card.addView(detailText)
        inner.addView(card)

        explainText = TextView(this).apply {
            text = "यह Setup सिर्फ़ पहली बार (One-Time) होता है:\n" +
                "• 59.3 Lakh ऑफ़लाइन पज़ल्स, 3,865 ECO ओपनिंग्स और Latest Stockfish ARM64 को लोकल स्टोरेज में सेट किया जा रहा है।\n" +
                "• अगली बार से ऐप बिना इस स्क्रीन के 1–2 सेकंड में सीधे खुल जाएगा।\n" +
                "• Uninstall करने पर यह पूरा डेटा अपने आप साफ़ हो जाएगा।"
            setTextColor(Color.parseColor("#B8B4A8"))
            textSize = 12.5f
            setLineSpacing(dp(4).toFloat(), 1f)
            background = roundedBox("#1B1A17", "#2F2C26", 12)
            setPadding(dp(14), dp(14), dp(14), dp(14))
        }
        val expLp = LinearLayout.LayoutParams(
            LinearLayout.LayoutParams.MATCH_PARENT,
            LinearLayout.LayoutParams.WRAP_CONTENT
        )
        expLp.bottomMargin = dp(18)
        inner.addView(explainText, expLp)

        actionBox = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            visibility = View.GONE
        }

        val pickBtn = Button(this).apply {
            text = "📦  Select 59L Puzzle (.tar.gz / .tar)"
            isAllCaps = false
            setTextColor(Color.WHITE)
            textSize = 14f
            setTypeface(Typeface.DEFAULT_BOLD)
            background = roundedBox("#2E6B43", "#4FA36B", 10)
            setPadding(dp(16), dp(14), dp(16), dp(14))
            setOnClickListener { pickArchiveLauncher.launch(arrayOf("*/*")) }
        }
        val btnLp = LinearLayout.LayoutParams(
            LinearLayout.LayoutParams.MATCH_PARENT,
            LinearLayout.LayoutParams.WRAP_CONTENT
        )
        btnLp.bottomMargin = dp(10)
        actionBox.addView(pickBtn, btnLp)

        val skipBtn = Button(this).apply {
            text = "▶  Launch Johnny Chess Now"
            isAllCaps = false
            setTextColor(Color.parseColor("#D8DCE3"))
            textSize = 13.5f
            background = roundedBox("#252420", "#3D3A33", 10)
            setPadding(dp(14), dp(12), dp(14), dp(12))
            setOnClickListener {
                actionBox.visibility = View.GONE
                thread { bootPythonAndLoadUi() }
            }
        }
        actionBox.addView(skipBtn, LinearLayout.LayoutParams(
            LinearLayout.LayoutParams.MATCH_PARENT,
            LinearLayout.LayoutParams.WRAP_CONTENT
        ))
        inner.addView(actionBox, LinearLayout.LayoutParams(
            LinearLayout.LayoutParams.MATCH_PARENT,
            LinearLayout.LayoutParams.WRAP_CONTENT
        ))

        setupSplashScroll = ScrollView(this).apply {
            isFillViewport = true
            setBackgroundColor(Color.parseColor("#161512"))
            visibility = View.GONE
            addView(inner)
        }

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

    private fun uiUpdate(
        status: String? = null,
        detail: String? = null,
        pct: Int? = null,
        title: String? = null
    ) {
        runOnUiThread {
            if (title != null) titleText.text = title
            if (status != null) statusText.text = status
            if (detail != null) detailText.text = detail
            if (pct != null) {
                val c = pct.coerceIn(0, 100)
                progressBar.isIndeterminate = false
                progressBar.progress = c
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
