package com.toeicstudy.app

import android.content.Context
import android.os.Handler
import android.os.Looper
import android.speech.tts.TextToSpeech
import android.speech.tts.UtteranceProgressListener
import android.speech.tts.Voice
import android.webkit.JavascriptInterface
import android.webkit.WebView
import org.json.JSONObject
import java.util.Locale

class AndroidTtsBridge(
    context: Context,
    private val webView: WebView,
) : TextToSpeech.OnInitListener {

    private data class SpeakRequest(
        val utteranceId: String,
        val text: String,
        val lang: String,
        val rate: Float,
        val pitch: Float,
        val gender: String,
    )

    private val mainHandler = Handler(Looper.getMainLooper())
    private val lock = Any()

    private var tts: TextToSpeech? = null
    private var initState: Int = STATE_INITIALIZING
    private var pendingRequest: SpeakRequest? = null
    private var isShutdown: Boolean = false

    companion object {
        private const val STATE_INITIALIZING = 0
        private const val STATE_READY = 1
        private const val STATE_FAILED = 2

        private val FEMALE_HINTS = listOf("female", "sfg", "tpf", "iol", "fis", "wavenet-c", "wavenet-e", "wavenet-f")
        private val MALE_HINTS = listOf("male", "iom", "tpm", "sfb", "wavenet-a", "wavenet-b", "wavenet-d")
    }

    init {
        tts = TextToSpeech(context.applicationContext, this)
    }

    override fun onInit(status: Int) {
        val queued: SpeakRequest?
        synchronized(lock) {
            if (isShutdown) return
            if (status == TextToSpeech.SUCCESS) {
                initState = STATE_READY
                tts?.setOnUtteranceProgressListener(object : UtteranceProgressListener() {
                    override fun onStart(utteranceId: String?) {
                        // No-op; progress UI updates immediately on JS step start
                    }

                    override fun onDone(utteranceId: String?) {
                        if (!utteranceId.isNullOrEmpty()) {
                            notifyJs(utteranceId, "done", "")
                        }
                    }

                    @Deprecated("Deprecated in Android API")
                    override fun onError(utteranceId: String?) {
                        if (!utteranceId.isNullOrEmpty()) {
                            notifyJs(utteranceId, "error", "tts_playback_error")
                        }
                    }

                    override fun onError(utteranceId: String?, errorCode: Int) {
                        if (!utteranceId.isNullOrEmpty()) {
                            notifyJs(utteranceId, "error", "tts_error_$errorCode")
                        }
                    }
                })
                queued = pendingRequest
                pendingRequest = null
            } else {
                initState = STATE_FAILED
                queued = pendingRequest
                pendingRequest = null
            }
        }

        if (queued != null) {
            if (initState == STATE_READY) {
                dispatchSpeak(queued)
            } else {
                notifyJs(queued.utteranceId, "error", "tts_init_failed")
            }
        }
    }

    @JavascriptInterface
    fun speak(
        utteranceId: String,
        text: String,
        lang: String,
        rate: Float,
        pitch: Float,
        gender: String,
    ) {
        val req = SpeakRequest(
            utteranceId = utteranceId,
            text = text.trim(),
            lang = lang.ifBlank { "en-US" },
            rate = rate.coerceIn(0.5f, 2.0f),
            pitch = pitch.coerceIn(0.6f, 1.5f),
            gender = gender.lowercase(Locale.ROOT),
        )
        if (req.text.isEmpty()) {
            notifyJs(req.utteranceId, "done", "")
            return
        }

        val action: Int
        synchronized(lock) {
            if (isShutdown) return
            action = initState
            if (action == STATE_INITIALIZING) {
                pendingRequest = req
            }
        }

        when (action) {
            STATE_READY -> dispatchSpeak(req)
            STATE_FAILED -> notifyJs(req.utteranceId, "error", "tts_unavailable")
        }
    }

    @JavascriptInterface
    fun stop() {
        synchronized(lock) {
            pendingRequest = null
            if (!isShutdown && initState == STATE_READY) {
                runCatching { tts?.stop() }
            }
        }
    }

    fun shutdown() {
        synchronized(lock) {
            isShutdown = true
            pendingRequest = null
            runCatching {
                tts?.stop()
                tts?.shutdown()
            }
            tts = null
        }
    }

    private fun dispatchSpeak(req: SpeakRequest) {
        synchronized(lock) {
            val engine = tts ?: return
            if (isShutdown || initState != STATE_READY) return

            val targetLocale = Locale.forLanguageTag(req.lang)
            val avail = engine.isLanguageAvailable(targetLocale)
            val chosenLocale = if (avail >= TextToSpeech.LANG_AVAILABLE) targetLocale else Locale.US
            engine.language = chosenLocale

            pickBestVoice(engine, chosenLocale, req.gender)?.let { voice ->
                runCatching { engine.voice = voice }
            }

            engine.setSpeechRate(req.rate)
            engine.setPitch(req.pitch)

            val res = engine.speak(req.text, TextToSpeech.QUEUE_FLUSH, null, req.utteranceId)
            if (res == TextToSpeech.ERROR) {
                notifyJs(req.utteranceId, "error", "tts_speak_failed")
            }
        }
    }

    private fun pickBestVoice(engine: TextToSpeech, locale: Locale, gender: String): Voice? {
        val allVoices = runCatching { engine.voices }.getOrNull() ?: return null
        if (allVoices.isEmpty()) return null

        val langMatches = allVoices.filter { v ->
            v.locale != null && v.locale.language.equals(locale.language, ignoreCase = true)
        }
        if (langMatches.isEmpty()) return null

        val offline = langMatches.filter { !it.isNetworkConnectionRequired }
        val pool0 = if (offline.isNotEmpty()) offline else langMatches

        val countryMatches = pool0.filter {
            locale.country.isNotEmpty() && it.locale.country.equals(locale.country, ignoreCase = true)
        }
        val pool = if (countryMatches.isNotEmpty()) countryMatches else pool0

        if (gender == "female" || gender == "male") {
            val hints = if (gender == "female") FEMALE_HINTS else MALE_HINTS
            val matched = pool.firstOrNull { v ->
                val lower = v.name.lowercase(Locale.ROOT)
                hints.any { lower.contains(it) }
            }
            if (matched != null) return matched
        }
        return pool.minByOrNull { it.latency }
    }

    private fun notifyJs(utteranceId: String, eventType: String, detail: String) {
        val js = "window.__toeicAndroidTtsCallback && window.__toeicAndroidTtsCallback(" +
            "${JSONObject.quote(utteranceId)}, ${JSONObject.quote(eventType)}, ${JSONObject.quote(detail)});"
        mainHandler.post {
            if (!isShutdown) {
                webView.evaluateJavascript(js, null)
            }
        }
    }
}
