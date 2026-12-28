package com.toeicstudy.app

import android.annotation.SuppressLint
import android.app.Activity
import android.content.Intent
import android.content.pm.ApplicationInfo
import android.net.Uri
import android.os.Bundle
import android.view.View
import android.webkit.ValueCallback
import android.webkit.WebChromeClient
import android.webkit.WebResourceRequest
import android.webkit.WebSettings
import android.webkit.WebView
import android.webkit.WebViewClient
import android.widget.Button
import android.widget.ProgressBar
import android.widget.TextView
import android.widget.Toast
import androidx.activity.OnBackPressedCallback
import androidx.activity.enableEdgeToEdge
import androidx.activity.result.contract.ActivityResultContracts
import androidx.appcompat.app.AppCompatActivity
import androidx.core.view.ViewCompat
import androidx.core.view.WindowInsetsCompat

class MainActivity : AppCompatActivity() {

    private lateinit var webView: WebView
    private lateinit var splashOverlay: View
    private lateinit var splashProgress: ProgressBar
    private lateinit var splashStatus: TextView
    private lateinit var splashRetryBtn: Button

    private var ttsBridge: AndroidTtsBridge? = null
    private var fileChooserCallback: ValueCallback<Array<Uri>>? = null
    private var lastBackPressedMs: Long = 0L
    private var pageLoadedOnce: Boolean = false

    private val fileChooserLauncher = registerForActivityResult(
        ActivityResultContracts.StartActivityForResult(),
    ) { result ->
        val callback = fileChooserCallback
        fileChooserCallback = null
        if (callback == null) return@registerForActivityResult

        val uris: Array<Uri>? = if (result.resultCode == Activity.RESULT_OK) {
            val data = result.data
            when {
                data?.clipData != null -> {
                    val clip = data.clipData!!
                    Array(clip.itemCount) { i -> clip.getItemAt(i).uri }
                }
                data?.data != null -> arrayOf(data.data!!)
                else -> null
            }
        } else {
            null
        }
        callback.onReceiveValue(uris)
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        enableEdgeToEdge()
        super.onCreate(savedInstanceState)
        setContentView(R.layout.activity_main)

        val rootContainer: View = findViewById(R.id.root_container)
        ViewCompat.setOnApplyWindowInsetsListener(rootContainer) { view, insets ->
            val bars = insets.getInsets(
                WindowInsetsCompat.Type.systemBars() or WindowInsetsCompat.Type.ime(),
            )
            view.setPadding(bars.left, bars.top, bars.right, bars.bottom)
            insets
        }

        webView = findViewById(R.id.toeic_webview)
        splashOverlay = findViewById(R.id.splash_overlay)
        splashProgress = findViewById(R.id.splash_progress)
        splashStatus = findViewById(R.id.splash_status)
        splashRetryBtn = findViewById(R.id.splash_retry_btn)

        configureWebView()
        setupBackNavigation()

        splashRetryBtn.setOnClickListener {
            startLocalServerAndLoad()
        }

        startLocalServerAndLoad()
    }

    @SuppressLint("SetJavaScriptEnabled")
    private fun configureWebView() {
        val isDebuggable = (applicationInfo.flags and ApplicationInfo.FLAG_DEBUGGABLE) != 0
        WebView.setWebContentsDebuggingEnabled(isDebuggable)

        webView.settings.apply {
            javaScriptEnabled = true
            domStorageEnabled = true
            databaseEnabled = true
            mediaPlaybackRequiresUserGesture = false
            allowFileAccess = false
            allowContentAccess = true
            builtInZoomControls = false
            displayZoomControls = false
            useWideViewPort = true
            loadWithOverviewMode = true
            mixedContentMode = WebSettings.MIXED_CONTENT_NEVER_ALLOW
            cacheMode = WebSettings.LOAD_DEFAULT
        }

        val tts = AndroidTtsBridge(this, webView)
        ttsBridge = tts
        webView.addJavascriptInterface(tts, "AndroidTTS")
        webView.addJavascriptInterface(AndroidFileBridge(this), "AndroidBridge")

        webView.webViewClient = object : WebViewClient() {
            override fun shouldOverrideUrlLoading(
                view: WebView?,
                request: WebResourceRequest?,
            ): Boolean {
                val uri = request?.url ?: return false
                val host = uri.host.orEmpty().lowercase()
                val scheme = uri.scheme.orEmpty().lowercase()

                if ((scheme == "http" || scheme == "https") && (host == "127.0.0.1" || host == "localhost")) {
                    return false
                }
                if (scheme == "https" || scheme == "http") {
                    runCatching { startActivity(Intent(Intent.ACTION_VIEW, uri)) }
                }
                return true
            }

            override fun onPageFinished(view: WebView?, url: String?) {
                super.onPageFinished(view, url)
                if (!pageLoadedOnce && !url.isNullOrBlank() && url.startsWith("http://127.0.0.1:")) {
                    pageLoadedOnce = true
                    webView.visibility = View.VISIBLE
                    splashOverlay.visibility = View.GONE
                }
            }
        }

        webView.webChromeClient = object : WebChromeClient() {
            override fun onShowFileChooser(
                webView: WebView?,
                filePathCallback: ValueCallback<Array<Uri>>?,
                fileChooserParams: FileChooserParams?,
            ): Boolean {
                fileChooserCallback?.onReceiveValue(null)
                fileChooserCallback = filePathCallback

                val intent = Intent(Intent.ACTION_GET_CONTENT).apply {
                    addCategory(Intent.CATEGORY_OPENABLE)
                    type = "*/*"
                    putExtra(
                        Intent.EXTRA_MIME_TYPES,
                        arrayOf(
                            "application/json",
                            "text/csv",
                            "text/comma-separated-values",
                            "text/plain",
                        ),
                    )
                }
                return try {
                    fileChooserLauncher.launch(intent)
                    true
                } catch (_: Exception) {
                    fileChooserCallback?.onReceiveValue(null)
                    fileChooserCallback = null
                    false
                }
            }
        }
    }

    private fun setupBackNavigation() {
        onBackPressedDispatcher.addCallback(
            this,
            object : OnBackPressedCallback(true) {
                override fun handleOnBackPressed() {
                    if (!pageLoadedOnce) {
                        finish()
                        return
                    }
                    webView.evaluateJavascript(
                        "(function(){return Boolean(window.TOEICBridge && window.TOEICBridge.handleBack());})()",
                    ) { result ->
                        if (result == "true") {
                            return@evaluateJavascript
                        }
                        val now = System.currentTimeMillis()
                        if (now - lastBackPressedMs < 2000L) {
                            finish()
                        } else {
                            lastBackPressedMs = now
                            Toast.makeText(
                                this@MainActivity,
                                getString(R.string.back_exit_hint),
                                Toast.LENGTH_SHORT,
                            ).show()
                        }
                    }
                }
            },
        )
    }

    private fun startLocalServerAndLoad(forceRestart: Boolean = false) {
        if (forceRestart) {
            pageLoadedOnce = false
            webView.visibility = View.INVISIBLE
        }
        splashOverlay.visibility = View.VISIBLE
        splashProgress.visibility = View.VISIBLE
        splashRetryBtn.visibility = View.GONE
        splashStatus.text = if (forceRestart) {
            "Đang khởi động lại để áp dụng bản cập nhật..."
        } else {
            getString(R.string.loading_subtitle)
        }

        val app = application as ToeicApp
        val onStatus: (String) -> Unit = { msg ->
            runOnUiThread { splashStatus.text = msg }
        }
        val onComplete: (LocalServerManager.BootstrapResult) -> Unit = { result ->
            runOnUiThread {
                when (result) {
                    is LocalServerManager.BootstrapResult.Ready -> {
                        if (forceRestart) {
                            webView.clearCache(true)
                        }
                        webView.loadUrl(result.url)
                    }
                    is LocalServerManager.BootstrapResult.Failure -> {
                        splashProgress.visibility = View.GONE
                        splashRetryBtn.visibility = View.VISIBLE
                        splashStatus.text = "Lỗi khởi động: ${result.message}"
                    }
                }
            }
        }
        if (forceRestart) {
            app.serverManager.restartServer(onStatus = onStatus, onComplete = onComplete)
        } else {
            app.serverManager.ensureStarted(onStatus = onStatus, onComplete = onComplete)
        }
    }

    fun restartLocalServerAndReload() {
        startLocalServerAndLoad(forceRestart = true)
    }

    override fun onDestroy() {
        fileChooserCallback?.onReceiveValue(null)
        fileChooserCallback = null
        ttsBridge?.shutdown()
        ttsBridge = null
        webView.stopLoading()
        webView.removeJavascriptInterface("AndroidTTS")
        webView.removeJavascriptInterface("AndroidBridge")
        webView.destroy()
        super.onDestroy()
    }
}
