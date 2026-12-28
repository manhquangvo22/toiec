package com.toeicstudy.app

import android.app.Activity
import android.content.Intent
import android.os.Handler
import android.os.Looper
import android.webkit.JavascriptInterface
import android.widget.Toast
import androidx.core.content.FileProvider
import java.io.File

class AndroidFileBridge(private val activity: Activity) {

    private val mainHandler = Handler(Looper.getMainLooper())

    @JavascriptInterface
    fun exportTextFile(filename: String, mimeType: String, content: String) {
        val safeName = sanitizeFilename(filename)
        val safeMime = mimeType.trim().ifEmpty { "application/json" }

        val exportDir = File(activity.cacheDir, "exports")
        exportDir.mkdirs()
        pruneOldExports(exportDir, maxKeep = 20)

        val outFile = File(exportDir, safeName)
        outFile.writeText(content, Charsets.UTF_8)

        val contentUri = FileProvider.getUriForFile(
            activity,
            "${activity.packageName}.fileprovider",
            outFile,
        )

        mainHandler.post {
            try {
                val shareIntent = Intent(Intent.ACTION_SEND).apply {
                    type = safeMime
                    putExtra(Intent.EXTRA_STREAM, contentUri)
                    putExtra(Intent.EXTRA_SUBJECT, safeName)
                    addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
                }
                val chooser = Intent.createChooser(
                    shareIntent,
                    activity.getString(R.string.share_export_title),
                )
                activity.startActivity(chooser)
            } catch (exc: Exception) {
                Toast.makeText(
                    activity,
                    "Không thể mở bảng chia sẻ: ${exc.message ?: "lỗi không xác định"}",
                    Toast.LENGTH_LONG,
                ).show()
            }
        }
    }

    @JavascriptInterface
    fun restartApp() {
        mainHandler.post {
            (activity as? MainActivity)?.restartLocalServerAndReload()
        }
    }

    private fun sanitizeFilename(raw: String): String {
        val base = raw.substringAfterLast('/').substringAfterLast('\\').trim()
        val cleaned = base.replace(Regex("[^A-Za-z0-9._-]"), "_")
            .trimStart('.')
            .take(120)
        return cleaned.ifEmpty { "toeic-study-backup.json" }
    }

    private fun pruneOldExports(dir: File, maxKeep: Int) {
        val files = dir.listFiles()?.sortedByDescending { it.lastModified() } ?: return
        if (files.size <= maxKeep) return
        files.drop(maxKeep).forEach { runCatching { it.delete() } }
    }
}
