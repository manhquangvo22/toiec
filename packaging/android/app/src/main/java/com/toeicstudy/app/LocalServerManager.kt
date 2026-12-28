package com.toeicstudy.app

import android.content.Context
import com.chaquo.python.Python
import com.chaquo.python.android.AndroidPlatform
import java.io.BufferedInputStream
import java.io.File
import java.io.FileOutputStream
import java.net.HttpURLConnection
import java.net.Proxy
import java.net.URL
import java.util.concurrent.Executors
import java.util.zip.ZipInputStream
import org.json.JSONObject

class LocalServerManager(private val appContext: Context) {

    sealed class BootstrapResult {
        data class Ready(val url: String) : BootstrapResult()
        data class Failure(val message: String) : BootstrapResult()
    }

    private val executor = Executors.newSingleThreadExecutor { runnable ->
        Thread(runnable, "toeic-android-bootstrap").apply { isDaemon = true }
    }
    private val lock = Any()

    @Volatile
    private var cachedUrl: String? = null

    fun ensureStarted(
        onStatus: (String) -> Unit,
        onComplete: (BootstrapResult) -> Unit,
        forceRestart: Boolean = false,
    ) {
        val dataDir = File(appContext.filesDir, "data")
        val existing = cachedUrl
        if (
            !forceRestart &&
            !hasPendingOtaRestart(dataDir) &&
            !existing.isNullOrBlank() &&
            isHealthOk(existing)
        ) {
            onComplete(BootstrapResult.Ready(existing))
            return
        }

        executor.execute {
            val result = synchronized(lock) {
                try {
                    val mustRestart = forceRestart || hasPendingOtaRestart(dataDir)
                    val already = cachedUrl
                    if (!mustRestart && !already.isNullOrBlank() && isHealthOk(already)) {
                        return@synchronized BootstrapResult.Ready(already)
                    }
                    if (mustRestart) {
                        cachedUrl = null
                    }

                    val bundleDir = File(appContext.filesDir, "bundle")
                    dataDir.mkdirs()

                    onStatus("Đang kiểm tra kho đề & tài nguyên offline...")
                    ensureBundleExtracted(bundleDir)

                    onStatus(
                        if (mustRestart) {
                            "Đang khởi động lại máy chủ để nạp bản cập nhật mới..."
                        } else {
                            "Đang khởi động máy chủ học tập cục bộ..."
                        },
                    )
                    if (!Python.isStarted()) {
                        Python.start(AndroidPlatform(appContext))
                    }
                    val py = Python.getInstance()
                    val bootModule = py.getModule("toeic_android_boot")
                    val entryMethod = if (mustRestart) "restart_server" else "start_server"
                    val url = bootModule.callAttr(
                        entryMethod,
                        bundleDir.absolutePath,
                        dataDir.absolutePath,
                    ).toString().trim()

                    if (url.isEmpty() || !isHealthOk(url)) {
                        throw IllegalStateException("Máy chủ cục bộ không phản hồi kiểm tra /api/health")
                    }

                    cachedUrl = url
                    BootstrapResult.Ready(url)
                } catch (exc: Throwable) {
                    BootstrapResult.Failure(
                        exc.message?.takeIf { it.isNotBlank() }
                            ?: "${exc.javaClass.simpleName}: không thể khởi động ứng dụng",
                    )
                }
            }
            onComplete(result)
        }
    }

    fun restartServer(
        onStatus: (String) -> Unit,
        onComplete: (BootstrapResult) -> Unit,
    ) {
        ensureStarted(onStatus = onStatus, onComplete = onComplete, forceRestart = true)
    }

    private fun hasPendingOtaRestart(dataDir: File): Boolean {
        val stateFile = File(dataDir, "ota_state.json")
        if (!stateFile.isFile) return false
        return runCatching {
            val obj = JSONObject(stateFile.readText(Charsets.UTF_8))
            obj.optBoolean("pending_restart", false)
        }.getOrDefault(false)
    }

    private fun ensureBundleExtracted(bundleDir: File) {
        val expectedFingerprint = appContext.assets
            .open("bundle_fingerprint.txt")
            .bufferedReader(Charsets.UTF_8)
            .use { it.readText().trim() }

        val fpFile = File(bundleDir, ".fingerprint")
        if (
            expectedFingerprint.isNotEmpty() &&
            fpFile.isFile &&
            runCatching { fpFile.readText(Charsets.UTF_8).trim() }.getOrNull() == expectedFingerprint &&
            File(bundleDir, "toeic_plan").isDirectory &&
            File(bundleDir, "toeic_web/static").isDirectory
        ) {
            return
        }

        val parentDir = bundleDir.parentFile ?: appContext.filesDir
        val stagingDir = File(parentDir, ".bundle.staging")
        val backupDir = File(parentDir, ".bundle.old")
        if (stagingDir.exists()) {
            stagingDir.deleteRecursively()
        }
        stagingDir.mkdirs()

        val stagingCanonical = stagingDir.canonicalPath
        val stagingPrefix = stagingCanonical + File.separator

        try {
            appContext.assets.open("toeic_bundle.zip").use { rawIn ->
                ZipInputStream(BufferedInputStream(rawIn, 65536)).use { zis ->
                    val buffer = ByteArray(65536)
                    while (true) {
                        val entry = zis.nextEntry ?: break
                        val rawName = entry.name
                        if (rawName.isBlank() || rawName.startsWith("/") || rawName.contains("\\")) {
                            throw SecurityException("Đường dẫn tệp nén không hợp lệ: $rawName")
                        }
                        val outFile = File(stagingDir, rawName).canonicalFile
                        if (outFile.path != stagingCanonical && !outFile.path.startsWith(stagingPrefix)) {
                            throw SecurityException("Chặn đường dẫn Zip-Slip: $rawName")
                        }
                        if (entry.isDirectory) {
                            outFile.mkdirs()
                        } else {
                            outFile.parentFile?.mkdirs()
                            FileOutputStream(outFile).use { fos ->
                                while (true) {
                                    val count = zis.read(buffer)
                                    if (count <= 0) break
                                    fos.write(buffer, 0, count)
                                }
                            }
                        }
                        zis.closeEntry()
                    }
                }
            }

            File(stagingDir, ".fingerprint").writeText(expectedFingerprint + "\n", Charsets.UTF_8)

            if (backupDir.exists()) {
                backupDir.deleteRecursively()
            }
            if (bundleDir.exists() && !bundleDir.renameTo(backupDir)) {
                bundleDir.deleteRecursively()
            }
            if (!stagingDir.renameTo(bundleDir)) {
                if (backupDir.exists() && !bundleDir.exists()) {
                    backupDir.renameTo(bundleDir)
                }
                throw IllegalStateException("Không thể cập nhật thư mục tài nguyên offline")
            }
            if (backupDir.exists()) {
                backupDir.deleteRecursively()
            }
        } catch (exc: Throwable) {
            stagingDir.deleteRecursively()
            throw exc
        }
    }

    private fun isHealthOk(baseUrl: String): Boolean {
        return try {
            val conn = (URL("${baseUrl.trimEnd('/')}/api/health").openConnection(Proxy.NO_PROXY) as HttpURLConnection)
            conn.connectTimeout = 1500
            conn.readTimeout = 1500
            conn.requestMethod = "GET"
            conn.useCaches = false
            try {
                conn.responseCode == 200
            } finally {
                conn.disconnect()
            }
        } catch (_: Exception) {
            false
        }
    }
}
