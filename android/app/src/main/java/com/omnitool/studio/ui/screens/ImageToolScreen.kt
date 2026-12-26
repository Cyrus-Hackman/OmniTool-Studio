package com.omnitool.studio.ui.screens

import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.ColorMatrix
import android.graphics.ColorMatrixColorFilter
import android.graphics.Matrix
import android.graphics.Paint
import android.net.Uri
import android.os.Build
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.Image
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.Checkbox
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.FilterChip
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Slider
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.exifinterface.media.ExifInterface
import com.omnitool.studio.data.AppDatabase
import com.omnitool.studio.data.ProcessingQueue
import com.omnitool.studio.ui.components.MutedCaption
import com.omnitool.studio.ui.components.SectionCard
import com.omnitool.studio.ui.components.StatusBanner
import com.omnitool.studio.util.FileUtils
import com.omnitool.studio.util.SimpleGifEncoder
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
    BMP("BMP", "bmp", "image/bmp"),
    ICO("ICO", "ico", "image/x-icon"),
    GIF("GIF", "gif", "image/gif"),
}

private fun writeGif(bitmap: Bitmap, dest: File) {
    FileOutputStream(dest).use { out ->
        val encoder = SimpleGifEncoder(out)
        encoder.start(bitmap.width, bitmap.height)
        encoder.addFrame(bitmap, 10)
        encoder.finish()
    }
}

private fun writeBmp(bitmap: Bitmap, dest: File) {
    val w = bitmap.width
    val h = bitmap.height
    val rowBytes = w * 3
    val pad = (4 - (rowBytes % 4)) % 4
    val imageSize = (rowBytes + pad) * h
    val fileSize = 54 + imageSize
    val pixels = IntArray(w * h)
    bitmap.getPixels(pixels, 0, w, 0, 0, w, h)
    FileOutputStream(dest).use { out ->
        val header = ByteArray(54)
        header[0] = 'B'.code.toByte(); header[1] = 'M'.code.toByte()
        fun putInt(off: Int, v: Int) {
            header[off] = (v and 0xFF).toByte()
            header[off + 1] = ((v ushr 8) and 0xFF).toByte()
            header[off + 2] = ((v ushr 16) and 0xFF).toByte()
            header[off + 3] = ((v ushr 24) and 0xFF).toByte()
        }
        fun putShort(off: Int, v: Int) {
            header[off] = (v and 0xFF).toByte()
            header[off + 1] = ((v ushr 8) and 0xFF).toByte()
        }
        putInt(2, fileSize); putInt(10, 54); putInt(14, 40)
        putInt(18, w); putInt(22, h); putShort(26, 1); putShort(28, 24); putInt(34, imageSize)
        out.write(header)
        val row = ByteArray(rowBytes + pad)
        for (y in h - 1 downTo 0) {
            var pos = 0
            val off = y * w
            for (x in 0 until w) {
                val c = pixels[off + x]
                row[pos++] = (c and 0xFF).toByte()          // B
                row[pos++] = ((c ushr 8) and 0xFF).toByte() // G
                row[pos++] = ((c ushr 16) and 0xFF).toByte()// R
            }
            out.write(row)
        }
    }
}

private fun writeIco(bitmap: Bitmap, dest: File) {
    // Modern PNG-in-ICO container (max 256x256, supported by Windows/Linux/browsers)
    val maxDim = 256
    val scaled = if (bitmap.width > maxDim || bitmap.height > maxDim) {
        val ratio = minOf(maxDim.toFloat() / bitmap.width, maxDim.toFloat() / bitmap.height)
        val tw = (bitmap.width * ratio).roundToInt().coerceIn(1, maxDim)
        val th = (bitmap.height * ratio).roundToInt().coerceIn(1, maxDim)
        Bitmap.createScaledBitmap(bitmap, tw, th, true)
    } else {
        bitmap
    }
    val baos = java.io.ByteArrayOutputStream()
    scaled.compress(Bitmap.CompressFormat.PNG, 100, baos)
    val pngBytes = baos.toByteArray()
    val wByte = if (scaled.width >= 256) 0 else scaled.width
    val hByte = if (scaled.height >= 256) 0 else scaled.height
    if (scaled !== bitmap) scaled.recycle()

    FileOutputStream(dest).use { out ->
        val header = ByteArray(22)
        // ICONDIR
        header[2] = 1; header[4] = 1
        // ICONDIRENTRY
        header[6] = wByte.toByte()
        header[7] = hByte.toByte()
        header[10] = 1 // color planes
        header[12] = 32 // bpp
        val size = pngBytes.size
        header[14] = (size and 0xFF).toByte()
        header[15] = ((size ushr 8) and 0xFF).toByte()
        header[16] = ((size ushr 16) and 0xFF).toByte()
        header[17] = ((size ushr 24) and 0xFF).toByte()
        header[18] = 22 // offset to PNG payload
        out.write(header)
        out.write(pngBytes)
    }
}

private enum class CropAspect(val label: String, val ratio: Float?) {
    NONE("No Crop", null),
    SQUARE("1:1", 1f),
    LAND_16_9("16:9", 16f / 9f),
    LAND_4_3("4:3", 4f / 3f),
    PORT_9_16("9:16", 9f / 16f),
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
fun ImageToolScreen() {
    val context = LocalContext.current
    val scope = rememberCoroutineScope()

    var selectedUri by remember { mutableStateOf<Uri?>(null) }
    var batchUris by remember { mutableStateOf<List<Uri>>(emptyList()) }
    var selectedName by remember { mutableStateOf("") }
    var originalSize by remember { mutableStateOf(0L) }
    var previewBmp by remember { mutableStateOf<Bitmap?>(null) }
    var exifSummary by remember { mutableStateOf<String?>(null) }

    var format by remember { mutableStateOf(ImgFormat.JPEG) }
    var quality by remember { mutableFloatStateOf(80f) }
    var maxWidth by remember { mutableStateOf<Int?>(null) }
    var rotationDeg by remember { mutableIntStateOf(0) }
    var flipH by remember { mutableStateOf(false) }
    var flipV by remember { mutableStateOf(false) }
    var cropAspect by remember { mutableStateOf(CropAspect.NONE) }
    var brightness by remember { mutableFloatStateOf(0f) } // -100..100
    var contrast by remember { mutableFloatStateOf(1f) }   // 0.5..2.0
    var saturation by remember { mutableFloatStateOf(1f) } // 0.0..2.0
    var watermarkText by remember { mutableStateOf("") }
    var stripExif by remember { mutableStateOf(true) }

    var busy by remember { mutableStateOf(false) }
    var statusMsg by remember { mutableStateOf<String?>(null) }
    var isError by remember { mutableStateOf(false) }
    var outputFile by remember { mutableStateOf<File?>(null) }

    val picker = rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()) { uri ->
        if (uri != null) {
            selectedUri = uri
            selectedName = FileUtils.getFileName(context, uri)
            originalSize = FileUtils.getFileSize(context, uri)
            outputFile = null
            statusMsg = null
            exifSummary = null
            scope.launch {
                val (thumb, exif) = withContext(Dispatchers.IO) {
                    val opts = BitmapFactory.Options().apply { inSampleSize = 4 }
                    val bmp = context.contentResolver.openInputStream(uri)?.use {
                        BitmapFactory.decodeStream(it, null, opts)
                    }
                    val exifTxt = try {
                        context.contentResolver.openInputStream(uri)?.use { inp ->
                            val e = ExifInterface(inp)
                            val parts = listOfNotNull(
                                e.getAttribute(ExifInterface.TAG_MAKE)?.let { "Make: $it" },
                                e.getAttribute(ExifInterface.TAG_MODEL)?.let { "Model: $it" },
                                e.getAttribute(ExifInterface.TAG_DATETIME)?.let { "Date: $it" },
                                e.getAttribute(ExifInterface.TAG_ORIENTATION)?.let { "Orientation: $it" },
                            )
                            if (parts.isEmpty()) "No camera EXIF tags found." else parts.joinToString(" • ")
                        }
                    } catch (_: Exception) {
                        "EXIF unavailable for this format."
                    }
                    bmp to exifTxt
                }
                previewBmp = thumb
                exifSummary = exif
            }
        }
    }

    val batchPicker = rememberLauncherForActivityResult(ActivityResultContracts.OpenMultipleDocuments()) { uris ->
        if (uris.isNotEmpty()) {
            batchUris = uris
            selectedUri = uris.first()
            selectedName = FileUtils.getFileName(context, uris.first())
            originalSize = FileUtils.getFileSize(context, uris.first())
            outputFile = null
            statusMsg = "Selected ${uris.size} image(s) for batch processing."
            isError = false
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
            Text("1. Choose Image", fontWeight = FontWeight.Bold)
            Row(modifier = Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                Button(
                    onClick = { picker.launch(arrayOf("image/*")) },
                    modifier = Modifier.weight(1f),
                ) {
                    Text(if (selectedUri == null) "Pick Image" else "Single Image")
                }
                OutlinedButton(
                    onClick = { batchPicker.launch(arrayOf("image/*")) },
                    modifier = Modifier.weight(1f),
                ) {
                    Text(if (batchUris.isEmpty()) "Batch Pick" else "Batch (${batchUris.size})")
                }
            }
            if (selectedUri != null) {
                MutedCaption("$selectedName (${FileUtils.formatBytes(originalSize)})")
            }
            exifSummary?.let { MutedCaption("EXIF: $it") }
            previewBmp?.let { bmp ->
                Image(
                    bitmap = bmp.asImageBitmap(),
                    contentDescription = "Preview",
                    modifier = Modifier
                        .fillMaxWidth()
                        .heightIn(max = 180.dp),
                )
            }
        }

        SectionCard {
            Text("2. Format, Quality & Resize", fontWeight = FontWeight.Bold)
            FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                ImgFormat.entries.forEach { f ->
                    FilterChip(
                        selected = format == f,
                        onClick = { format = f },
                        label = { Text(f.label) },
                    )
                }
            }
            if (format == ImgFormat.JPEG || format == ImgFormat.WEBP) {
                Text("Quality: ${quality.roundToInt()}%")
                Slider(value = quality, onValueChange = { quality = it }, valueRange = 15f..100f)
            }
            Text("Max Width")
            FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                listOf(null to "Original", 1920 to "1920px", 1280 to "1280px", 720 to "720px").forEach { (w, lbl) ->
                    FilterChip(selected = maxWidth == w, onClick = { maxWidth = w }, label = { Text(lbl) })
                }
            }
        }

        SectionCard {
            Text("3. Crop, Rotate & Flip", fontWeight = FontWeight.Bold)
            FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                CropAspect.entries.forEach { c ->
                    FilterChip(selected = cropAspect == c, onClick = { cropAspect = c }, label = { Text(c.label) })
                }
            }
            FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                listOf(0, 90, 180, 270).forEach { deg ->
                    FilterChip(selected = rotationDeg == deg, onClick = { rotationDeg = deg }, label = { Text("${deg}°") })
                }
                FilterChip(selected = flipH, onClick = { flipH = !flipH }, label = { Text("Flip H") })
                FilterChip(selected = flipV, onClick = { flipV = !flipV }, label = { Text("Flip V") })
            }
        }

        SectionCard {
            Text("4. Color Adjustments & Watermark", fontWeight = FontWeight.Bold)
            Text("Brightness: ${brightness.roundToInt()}")
            Slider(value = brightness, onValueChange = { brightness = it }, valueRange = -100f..100f)
            Text("Contrast: ${"%.2f".format(contrast)}×")
            Slider(value = contrast, onValueChange = { contrast = it }, valueRange = 0.5f..2.0f)
            Text("Saturation: ${"%.2f".format(saturation)}×")
            Slider(value = saturation, onValueChange = { saturation = it }, valueRange = 0f..2.0f)
            OutlinedTextField(
                value = watermarkText,
                onValueChange = { watermarkText = it },
                label = { Text("Optional Watermark Text") },
                modifier = Modifier.fillMaxWidth(),
                singleLine = true,
            )
            Row(verticalAlignment = Alignment.CenterVertically) {
                Checkbox(checked = stripExif, onCheckedChange = { stripExif = it })
                Text("Strip camera EXIF metadata (privacy safe)")
            }
        }

        Button(
            onClick = {
                val uri = selectedUri ?: return@Button
                busy = true
                statusMsg = null
                isError = false
                ProcessingQueue.enqueue(
                    context = context,
                    title = "Process $selectedName → ${format.label}",
                    toolName = "Image Tools",
                    inputName = selectedName,
                    mimeType = format.mime,
                ) { onProgress ->
                    onProgress(0.15f)
                    val decoded = context.contentResolver.openInputStream(uri)?.use {
                        BitmapFactory.decodeStream(it)
                    } ?: error("Could not decode image.")

                    // Auto-respect EXIF orientation before transforms
                    val exifAngle = try {
                        context.contentResolver.openInputStream(uri)?.use { inp ->
                            when (ExifInterface(inp).getAttributeInt(ExifInterface.TAG_ORIENTATION, ExifInterface.ORIENTATION_NORMAL)) {
                                ExifInterface.ORIENTATION_ROTATE_90 -> 90f
                                ExifInterface.ORIENTATION_ROTATE_180 -> 180f
                                ExifInterface.ORIENTATION_ROTATE_270 -> 270f
                                else -> 0f
                            }
                        } ?: 0f
                    } catch (_: Exception) {
                        0f
                    }

                    val m = Matrix()
                    val totalAngle = exifAngle + rotationDeg.toFloat()
                    if (totalAngle != 0f) m.postRotate(totalAngle)
                    if (flipH || flipV) m.postScale(if (flipH) -1f else 1f, if (flipV) -1f else 1f)
                    var working = Bitmap.createBitmap(decoded, 0, 0, decoded.width, decoded.height, m, true)
                    if (working != decoded) decoded.recycle()

                    onProgress(0.4f)

                    // Center crop if ratio chosen
                    cropAspect.ratio?.let { targetRatio ->
                        val curRatio = working.width.toFloat() / working.height.toFloat()
                        val (cw, ch) = if (curRatio > targetRatio) {
                            (working.height * targetRatio).roundToInt() to working.height
                        } else {
                            working.width to (working.width / targetRatio).roundToInt()
                        }
                        val x = ((working.width - cw) / 2).coerceAtLeast(0)
                        val y = ((working.height - ch) / 2).coerceAtLeast(0)
                        val cropped = Bitmap.createBitmap(working, x, y, cw.coerceAtLeast(1), ch.coerceAtLeast(1))
                        if (cropped != working) working.recycle()
                        working = cropped
                    }

                    // Resize (never upscale)
                    if (maxWidth != null && working.width > maxWidth!!) {
                        val tw = maxWidth!!
                        val th = ((working.height.toDouble() / working.width) * tw).roundToInt().coerceAtLeast(1)
                        val scaled = Bitmap.createScaledBitmap(working, tw, th, true)
                        if (scaled != working) working.recycle()
                        working = scaled
                    }

                    onProgress(0.65f)

                    // Color adjustments & watermark
                    if (brightness != 0f || contrast != 1f || saturation != 1f || watermarkText.isNotBlank()) {
                        val outBmp = Bitmap.createBitmap(working.width, working.height, Bitmap.Config.ARGB_8888)
                        val canvas = Canvas(outBmp)
                        val satMatrix = ColorMatrix().apply { setSaturation(saturation) }
                        val t = (-0.5f * contrast + 0.5f) * 255f + brightness
                        val bcMatrix = ColorMatrix(
                            floatArrayOf(
                                contrast, 0f, 0f, 0f, t,
                                0f, contrast, 0f, 0f, t,
                                0f, 0f, contrast, 0f, t,
                                0f, 0f, 0f, 1f, 0f,
                            )
                        )
                        satMatrix.postConcat(bcMatrix)
                        val paint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
                            colorFilter = ColorMatrixColorFilter(satMatrix)
                        }
                        canvas.drawBitmap(working, 0f, 0f, paint)
                        if (watermarkText.isNotBlank()) {
                            val wmPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
                                color = Color.argb(175, 255, 255, 255)
                                textSize = (working.width * 0.045f).coerceIn(18f, 96f)
                                textAlign = Paint.Align.RIGHT
                                setShadowLayer(4f, 1f, 1f, Color.argb(160, 0, 0, 0))
                            }
                            canvas.drawText(
                                watermarkText,
                                working.width - wmPaint.textSize * 0.6f,
                                working.height - wmPaint.textSize * 0.6f,
                                wmPaint,
                            )
                        }
                        working.recycle()
                        working = outBmp
                    }

                    val stem = FileUtils.safeBaseName(selectedName)
                    val dest = FileUtils.uniqueCacheFile(context, "${stem}_edited", format.ext)
                    when (format) {
                        ImgFormat.BMP -> writeBmp(working, dest)
                        ImgFormat.ICO -> writeIco(working, dest)
                        ImgFormat.GIF -> writeGif(working, dest)
                        else -> {
                            val cf = when (format) {
                                ImgFormat.JPEG -> Bitmap.CompressFormat.JPEG
                                ImgFormat.PNG -> Bitmap.CompressFormat.PNG
                                else -> if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
                                    Bitmap.CompressFormat.WEBP_LOSSY
                                } else {
                                    @Suppress("DEPRECATION")
                                    Bitmap.CompressFormat.WEBP
                                }
                            }
                            FileOutputStream(dest).use { working.compress(cf, quality.roundToInt(), it) }
                        }
                    }
                    val dims = "${working.width}×${working.height}"
                    working.recycle()

                    val msg = "Done ($dims): ${FileUtils.formatBytes(originalSize)} → ${FileUtils.formatBytes(dest.length())}" +
                        if (stripExif) " • EXIF stripped" else ""
                    outputFile = dest
                    statusMsg = msg
                    busy = false
                    msg to dest
                }
                statusMsg = "Processing in background queue…"
                scope.launch {
                    AppDatabase.get(context) // ensure initialized
                }
            },
            enabled = selectedUri != null && !busy,
            modifier = Modifier.fillMaxWidth(),
        ) {
            if (busy) CircularProgressIndicator(strokeWidth = 2.dp) else Text("Process & Save Image")
        }

        if (batchUris.size > 1) {
            OutlinedButton(
                onClick = {
                    val urisSnapshot = batchUris.toList()
                    statusMsg = "Queued ${urisSnapshot.size} images for batch conversion → ${format.label}…"
                    isError = false
                    ProcessingQueue.enqueue(
                        context = context,
                        title = "Batch ${urisSnapshot.size} images → ${format.label}",
                        toolName = "Image Tools (Batch)",
                        inputName = "${urisSnapshot.size} files",
                        mimeType = format.mime,
                    ) { onProgress ->
                        var ok = 0
                        var lastOut: File? = null
                        urisSnapshot.forEachIndexed { idx, uri ->
                            val nm = FileUtils.getFileName(context, uri)
                            val bmp = context.contentResolver.openInputStream(uri)?.use { BitmapFactory.decodeStream(it) }
                            if (bmp != null) {
                                val scaled = if (maxWidth != null && bmp.width > maxWidth!!) {
                                    val tw = maxWidth!!
                                    val th = ((bmp.height.toDouble() / bmp.width) * tw).roundToInt().coerceAtLeast(1)
                                    Bitmap.createScaledBitmap(bmp, tw, th, true).also { if (it !== bmp) bmp.recycle() }
                                } else bmp
                                val dest = FileUtils.uniqueCacheFile(context, "${FileUtils.safeBaseName(nm)}_batch", format.ext)
                                when (format) {
                                    ImgFormat.BMP -> writeBmp(scaled, dest)
                                    ImgFormat.ICO -> writeIco(scaled, dest)
                                    ImgFormat.GIF -> writeGif(scaled, dest)
                                    else -> {
                                        val cf = when (format) {
                                            ImgFormat.JPEG -> Bitmap.CompressFormat.JPEG
                                            ImgFormat.PNG -> Bitmap.CompressFormat.PNG
                                            else -> if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
                                                Bitmap.CompressFormat.WEBP_LOSSY
                                            } else {
                                                @Suppress("DEPRECATION")
                                                Bitmap.CompressFormat.WEBP
                                            }
                                        }
                                        FileOutputStream(dest).use { scaled.compress(cf, quality.roundToInt(), it) }
                                    }
                                }
                                scaled.recycle()
                                FileUtils.saveToPublicStorage(context, dest, dest.name, format.mime, isImage = true)
                                lastOut = dest
                                ok++
                            }
                            onProgress((idx + 1).toFloat() / urisSnapshot.size)
                        }
                        val summary = "Batch complete: $ok/${urisSnapshot.size} saved to Pictures/OmniTool-Output."
                        statusMsg = summary
                        summary to lastOut
                    }
                },
                enabled = !busy,
                modifier = Modifier.fillMaxWidth(),
            ) {
                Text("Batch Convert All (${batchUris.size}) → ${format.label}")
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
                                    isError = false
                                    statusMsg = "Saved to $loc"
                                } catch (e: Exception) {
                                    isError = true
                                    statusMsg = "Save failed: ${e.message}"
                                }
                            }
                        },
                        modifier = Modifier.weight(1f),
                    ) { Text("Save to Gallery") }
                    OutlinedButton(
                        onClick = { FileUtils.shareFile(context, file, format.mime) },
                        modifier = Modifier.weight(1f),
                    ) { Text("Share") }
                }
            }
        }
    }
}
