package com.omnitool.studio.util

import android.content.ContentValues
import android.content.Context
import android.content.Intent
import android.net.Uri
import android.os.Build
import android.os.Environment
import android.provider.MediaStore
import android.provider.OpenableColumns
import androidx.core.content.FileProvider
import java.io.File
import java.util.Locale

object FileUtils {

    fun getFileName(context: Context, uri: Uri): String {
        var name = "file"
        context.contentResolver.query(uri, arrayOf(OpenableColumns.DISPLAY_NAME), null, null, null)
            ?.use { cursor ->
                if (cursor.moveToFirst()) {
                    val idx = cursor.getColumnIndex(OpenableColumns.DISPLAY_NAME)
                    if (idx >= 0) {
                        val value = cursor.getString(idx)
                        if (!value.isNullOrBlank()) name = value
                    }
                }
            }
        return name
    }

    fun getFileSize(context: Context, uri: Uri): Long {
        context.contentResolver.query(uri, arrayOf(OpenableColumns.SIZE), null, null, null)
            ?.use { cursor ->
                if (cursor.moveToFirst()) {
                    val idx = cursor.getColumnIndex(OpenableColumns.SIZE)
                    if (idx >= 0 && !cursor.isNull(idx)) {
                        return cursor.getLong(idx)
                    }
                }
            }
        return 0L
    }

    fun formatBytes(bytes: Long): String {
        if (bytes <= 0L) return "0 B"
        val units = arrayOf("B", "KB", "MB", "GB")
        var value = bytes.toDouble()
        var idx = 0
        while (value >= 1024.0 && idx < units.lastIndex) {
            value /= 1024.0
            idx++
        }
        return if (idx == 0) {
            "$bytes B"
        } else {
            String.format(Locale.US, "%.2f %s", value, units[idx])
        }
    }

    fun getOutputCacheDir(context: Context): File {
        val dir = File(context.cacheDir, "outputs")
        if (!dir.exists()) dir.mkdirs()
        return dir
    }

    fun safeBaseName(fileName: String): String {
        val dot = fileName.lastIndexOf('.')
        val stem = if (dot > 0) fileName.substring(0, dot) else fileName
        return stem.replace(Regex("[^A-Za-z0-9._-]"), "_").ifBlank { "output" }
    }

    fun uniqueCacheFile(context: Context, baseName: String, ext: String): File {
        val dir = getOutputCacheDir(context)
        val cleanExt = ext.trimStart('.')
        var file = File(dir, "$baseName.$cleanExt")
        var i = 1
        while (file.exists()) {
            file = File(dir, "${baseName}_$i.$cleanExt")
            i++
        }
        return file
    }

    /**
     * Save a generated file into the user's public Pictures/OmniTool-Output or Downloads/OmniTool-Output
     * folder using MediaStore (Android 10+) so it shows up directly in Files / Gallery / WhatsApp.
     */
    fun saveToPublicStorage(
        context: Context,
        sourceFile: File,
        displayName: String,
        mimeType: String,
        isImage: Boolean,
    ): String {
        val resolver = context.contentResolver
        return if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
            val collection = if (isImage) {
                MediaStore.Images.Media.getContentUri(MediaStore.VOLUME_EXTERNAL_PRIMARY)
            } else {
                MediaStore.Downloads.getContentUri(MediaStore.VOLUME_EXTERNAL_PRIMARY)
            }
            val relPath = if (isImage) {
                "${Environment.DIRECTORY_PICTURES}/OmniTool-Output"
            } else {
                "${Environment.DIRECTORY_DOWNLOADS}/OmniTool-Output"
            }
            val values = ContentValues().apply {
                put(MediaStore.MediaColumns.DISPLAY_NAME, displayName)
                put(MediaStore.MediaColumns.MIME_TYPE, mimeType)
                put(MediaStore.MediaColumns.RELATIVE_PATH, relPath)
                put(MediaStore.MediaColumns.IS_PENDING, 1)
            }
            val uri = resolver.insert(collection, values)
                ?: error("Could not create MediaStore entry for $displayName")
            resolver.openOutputStream(uri)?.use { out ->
                sourceFile.inputStream().use { inp -> inp.copyTo(out) }
            } ?: error("Could not write to $displayName")
            values.clear()
            values.put(MediaStore.MediaColumns.IS_PENDING, 0)
            resolver.update(uri, values, null, null)
            "$relPath/$displayName"
        } else {
            val parentDir = Environment.getExternalStoragePublicDirectory(
                if (isImage) Environment.DIRECTORY_PICTURES else Environment.DIRECTORY_DOWNLOADS
            )
            val targetDir = File(parentDir, "OmniTool-Output")
            if (!targetDir.exists()) targetDir.mkdirs()
            var dest = File(targetDir, displayName)
            var counter = 1
            val stem = displayName.substringBeforeLast('.', displayName)
            val ext = displayName.substringAfterLast('.', "")
            while (dest.exists()) {
                val numbered = if (ext.isNotEmpty()) "${stem}_$counter.$ext" else "${stem}_$counter"
                dest = File(targetDir, numbered)
                counter++
            }
            sourceFile.copyTo(dest, overwrite = false)
            dest.absolutePath
        }
    }

    fun shareFile(context: Context, file: File, mimeType: String) {
        val uri = FileProvider.getUriForFile(
            context,
            "${context.packageName}.fileprovider",
            file
        )
        val intent = Intent(Intent.ACTION_SEND).apply {
            type = mimeType
            putExtra(Intent.EXTRA_STREAM, uri)
            addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
        }
        context.startActivity(Intent.createChooser(intent, "Share with…"))
    }
}
