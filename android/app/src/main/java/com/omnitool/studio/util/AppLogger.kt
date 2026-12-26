package com.omnitool.studio.util

import android.content.Context
import java.io.File
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

/**
 * Lightweight in-app logger writing to filesDir/omnitool.log (mirrors desktop log viewer).
 */
object AppLogger {
    private const val LOG_FILE_NAME = "omnitool.log"
    private const val MAX_BYTES = 512 * 1024L
    private val fmt = SimpleDateFormat("yyyy-MM-dd HH:mm:ss", Locale.US)

    fun logFile(context: Context): File = File(context.filesDir, LOG_FILE_NAME)

    @Synchronized
    fun log(context: Context, level: String, tag: String, message: String) {
        runCatching {
            val file = logFile(context)
            if (file.exists() && file.length() > MAX_BYTES) {
                val tail = file.readLines().takeLast(400).joinToString("\n") + "\n"
                file.writeText(tail)
            }
            val line = "${fmt.format(Date())} [$level] $tag: $message\n"
            file.appendText(line)
        }
    }

    fun info(context: Context, tag: String, message: String) = log(context, "INFO", tag, message)
    fun warn(context: Context, tag: String, message: String) = log(context, "WARN", tag, message)
    fun error(context: Context, tag: String, message: String) = log(context, "ERROR", tag, message)

    fun readTail(context: Context, maxLines: Int = 500): String {
        val file = logFile(context)
        if (!file.exists()) return "(Log file does not exist yet.)"
        val lines = runCatching { file.readLines() }.getOrElse { return "Could not read log: ${it.message}" }
        return lines.takeLast(maxLines).joinToString("\n").ifBlank { "(Log file is empty.)" }
    }

    fun clear(context: Context) {
        runCatching { logFile(context).writeText("") }
    }
}
