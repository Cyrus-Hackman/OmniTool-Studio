package com.omnitool.studio.ui.screens

import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.net.Uri
import android.os.Build
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.FilterChip
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Slider
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import com.omnitool.studio.ui.components.MutedCaption
import com.omnitool.studio.ui.components.SectionCard
import com.omnitool.studio.ui.components.StatusBanner
import com.omnitool.studio.util.FileUtils
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import java.io.File
import java.io.FileOutputStream
import kotlin.math.roundToInt

private enum class ImgFormat(val label: String, val ext: String, val mime: String) {
    JPEG("JPEG", "jpg", "image/jpeg"),
    WEBP("WEBP", "webp", "image/webp"),
    PNG("PNG", "png", "image/png"),
}

@Composable
fun ImageToolScreen() {
    val context = LocalContext.current
    val scope = rememberCoroutineScope()

    var selectedUri by remember { mutableStateOf<Uri?>(null) }
    var selectedName by remember { mutableStateOf("") }
    var originalSize by remember { mutableStateOf(0L) }

    var format by remember { mutableStateOf(ImgFormat.JPEG) }
    var quality by remember { mutableFloatStateOf(78f) }
    var maxWidth by remember { mutableStateOf<Int?>(null) }

    var busy by remember { mutableStateOf(false) }
    var statusMsg by remember { mutableStateOf<String?>(null) }
    var isError by remember { mutableStateOf(false) }
    var outputFile by remember { mutableStateOf<File?>(null) }
    var savedLocation by remember { mutableStateOf<String?>(null) }

    val picker = rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()) { uri ->
        if (uri != null) {
            selectedUri = uri
            selectedName = FileUtils.getFileName(context, uri)
            originalSize = FileUtils.getFileSize(context, uri)
            outputFile = null
            savedLocation = null
            statusMsg = null
        }
    }

    Column(
        modifier = Modifier
            .fillMaxSize()
            .verticalScroll(rememberScrollState())
            .padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        SectionCard {
            Text("1. Choose an Image", fontWeight = FontWeight.Bold)
            Button(
                onClick = { picker.launch(arrayOf("image/*")) },
                modifier = Modifier.fillMaxWidth(),
            ) {
                Text(if (selectedUri == null) "Pick Image" else "Change Image")
            }
            if (selectedUri != null) {
                MutedCaption("Selected: $selectedName (${FileUtils.formatBytes(originalSize)})")
            }
        }

        SectionCard {
            Text("2. Output Format", fontWeight = FontWeight.Bold)
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                ImgFormat.entries.forEach { f ->
                    FilterChip(
                        selected = format == f,
                        onClick = { format = f },
                        label = { Text(f.label) },
                    )
                }
            }

            if (format != ImgFormat.PNG) {
                Text("Quality: ${quality.roundToInt()}%")
                Slider(
                    value = quality,
                    onValueChange = { quality = it },
                    valueRange = 15f..100f,
                )
            } else {
                MutedCaption("PNG uses lossless compression (quality slider not applicable).")
            }

            Text("Max Width")
            Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                listOf(null to "Original", 1920 to "1920", 1280 to "1280", 720 to "720").forEach { (w, lbl) ->
                    FilterChip(
                        selected = maxWidth == w,
                        onClick = { maxWidth = w },
                        label = { Text(lbl) },
                    )
                }
            }
        }

        Button(
            onClick = {
                val uri = selectedUri ?: return@Button
                busy = true
                statusMsg = null
                isError = false
                savedLocation = null
                scope.launch {
                    try {
                        val (outFile, newSize, dims) = withContext(Dispatchers.IO) {
                            val decoded = context.contentResolver.openInputStream(uri)?.use {
                                BitmapFactory.decodeStream(it)
                            } ?: error("Could not decode image.")

                            val resized = if (maxWidth != null && decoded.width > maxWidth!!) {
                                val targetW = maxWidth!!
                                val targetH = ((decoded.height.toDouble() / decoded.width) * targetW).roundToInt().coerceAtLeast(1)
                                Bitmap.createScaledBitmap(decoded, targetW, targetH, true).also {
                                    if (it != decoded) decoded.recycle()
                                }
                            } else {
                                decoded
                            }

                            val stem = FileUtils.safeBaseName(selectedName)
                            val dest = FileUtils.uniqueCacheFile(context, "${stem}_compressed", format.ext)
                            val compressFormat = when (format) {
                                ImgFormat.JPEG -> Bitmap.CompressFormat.JPEG
                                ImgFormat.PNG -> Bitmap.CompressFormat.PNG
                                ImgFormat.WEBP -> if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
                                    Bitmap.CompressFormat.WEBP_LOSSY
                                } else {
                                    @Suppress("DEPRECATION")
                                    Bitmap.CompressFormat.WEBP
                                }
                            }
                            FileOutputStream(dest).use { out ->
                                resized.compress(compressFormat, quality.roundToInt(), out)
                            }
                            val size = dest.length()
                            val info = "${resized.width}×${resized.height}"
                            resized.recycle()
                            Triple(dest, size, info)
                        }
                        outputFile = outFile
                        val pct = if (originalSize > 0) {
                            val diff = originalSize - newSize
                            val p = (diff.toDouble() / originalSize.toDouble() * 100.0).roundToInt()
                            if (p >= 0) " (${p}% smaller)" else " (${-p}% larger)"
                        } else ""
                        statusMsg = "Done ($dims): ${FileUtils.formatBytes(originalSize)} → ${FileUtils.formatBytes(newSize)}$pct"
                    } catch (e: Exception) {
                        isError = true
                        statusMsg = "Failed: ${e.message}"
                    } finally {
                        busy = false
                    }
                }
            },
            enabled = selectedUri != null && !busy,
            modifier = Modifier.fillMaxWidth(),
        ) {
            if (busy) {
                CircularProgressIndicator(strokeWidth = 2.dp)
            } else {
                Text("Compress & Convert")
            }
        }

        statusMsg?.let { StatusBanner(it, isError = isError) }

        outputFile?.let { file ->
            SectionCard {
                Text("Output Ready: ${file.name}", fontWeight = FontWeight.Bold)
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                ) {
                    Button(
                        onClick = {
                            scope.launch {
                                try {
                                    val loc = withContext(Dispatchers.IO) {
                                        FileUtils.saveToPublicStorage(context, file, file.name, format.mime, isImage = true)
                                    }
                                    savedLocation = loc
                                    isError = false
                                    statusMsg = "Saved to $loc"
                                } catch (e: Exception) {
                                    isError = true
                                    statusMsg = "Save failed: ${e.message}"
                                }
                            }
                        },
                        modifier = Modifier.weight(1f),
                    ) {
                        Text("Save to Gallery")
                    }
                    OutlinedButton(
                        onClick = { FileUtils.shareFile(context, file, format.mime) },
                        modifier = Modifier.weight(1f),
                    ) {
                        Text("Share")
                    }
                }
                savedLocation?.let { MutedCaption("Saved: $it") }
            }
        }
    }
}
