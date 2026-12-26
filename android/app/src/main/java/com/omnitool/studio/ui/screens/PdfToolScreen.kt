package com.omnitool.studio.ui.screens

import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.graphics.Color
import android.graphics.Rect
import android.graphics.pdf.PdfDocument
import android.graphics.pdf.PdfRenderer
import android.net.Uri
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
import java.io.ByteArrayOutputStream
import java.io.File
import java.io.FileOutputStream
import kotlin.math.min
import kotlin.math.roundToInt

private enum class PdfMode(val label: String) {
    IMAGES_TO_PDF("Images → PDF"),
    COMPRESS_PDF("Compress PDF"),
    PDF_TO_IMAGES("PDF → PNG"),
}

@Composable
fun PdfToolScreen() {
    val context = LocalContext.current
    val scope = rememberCoroutineScope()

    var mode by remember { mutableStateOf(PdfMode.IMAGES_TO_PDF) }
    var imageUris by remember { mutableStateOf<List<Uri>>(emptyList()) }
    var pdfUri by remember { mutableStateOf<Uri?>(null) }
    var pdfName by remember { mutableStateOf("") }
    var pdfSize by remember { mutableStateOf(0L) }
    var jpegQuality by remember { mutableFloatStateOf(60f) }

    var busy by remember { mutableStateOf(false) }
    var statusMsg by remember { mutableStateOf<String?>(null) }
    var isError by remember { mutableStateOf(false) }
    var outputPdf by remember { mutableStateOf<File?>(null) }

    val imgPicker = rememberLauncherForActivityResult(ActivityResultContracts.OpenMultipleDocuments()) { uris ->
        if (uris.isNotEmpty()) {
            imageUris = uris
            outputPdf = null
            statusMsg = null
        }
    }

    val pdfPicker = rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()) { uri ->
        if (uri != null) {
            pdfUri = uri
            pdfName = FileUtils.getFileName(context, uri)
            pdfSize = FileUtils.getFileSize(context, uri)
            outputPdf = null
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
        Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
            PdfMode.entries.forEach { m ->
                FilterChip(
                    selected = mode == m,
                    onClick = {
                        mode = m
                        statusMsg = null
                        outputPdf = null
                    },
                    label = { Text(m.label) },
                )
            }
        }

        when (mode) {
            PdfMode.IMAGES_TO_PDF -> {
                SectionCard {
                    Text("Images → Single PDF", fontWeight = FontWeight.Bold)
                    Button(
                        onClick = { imgPicker.launch(arrayOf("image/*")) },
                        modifier = Modifier.fillMaxWidth(),
                    ) {
                        Text(if (imageUris.isEmpty()) "Select Images" else "Change Images (${imageUris.size})")
                    }
                    MutedCaption("Combines multiple images into one A4-sized PDF document.")
                }

                Button(
                    onClick = {
                        busy = true
                        statusMsg = null
                        isError = false
                        scope.launch {
                            try {
                                val out = withContext(Dispatchers.IO) {
                                    val doc = PdfDocument()
                                    val pageW = 595
                                    val pageH = 842
                                    val margin = 24
                                    try {
                                        imageUris.forEachIndexed { idx, uri ->
                                            val bmp = context.contentResolver.openInputStream(uri)?.use {
                                                BitmapFactory.decodeStream(it)
                                            } ?: error("Failed to decode image ${idx + 1}")
                                            val pageInfo = PdfDocument.PageInfo.Builder(pageW, pageH, idx + 1).create()
                                            val page = doc.startPage(pageInfo)
                                            val canvas = page.canvas
                                            canvas.drawColor(Color.WHITE)
                                            val availW = pageW - margin * 2
                                            val availH = pageH - margin * 2
                                            val scale = min(availW.toFloat() / bmp.width, availH.toFloat() / bmp.height)
                                            val drawW = (bmp.width * scale).roundToInt()
                                            val drawH = (bmp.height * scale).roundToInt()
                                            val left = (pageW - drawW) / 2
                                            val top = (pageH - drawH) / 2
                                            canvas.drawBitmap(bmp, null, Rect(left, top, left + drawW, top + drawH), null)
                                            doc.finishPage(page)
                                            bmp.recycle()
                                        }
                                        val dest = FileUtils.uniqueCacheFile(context, "images_bundle", "pdf")
                                        FileOutputStream(dest).use { doc.writeTo(it) }
                                        dest
                                    } finally {
                                        doc.close()
                                    }
                                }
                                outputPdf = out
                                statusMsg = "Created ${out.name} (${imageUris.size} page(s), ${FileUtils.formatBytes(out.length())})"
                            } catch (e: Exception) {
                                isError = true
                                statusMsg = "Failed: ${e.message}"
                            } finally {
                                busy = false
                            }
                        }
                    },
                    enabled = imageUris.isNotEmpty() && !busy,
                    modifier = Modifier.fillMaxWidth(),
                ) {
                    if (busy) CircularProgressIndicator(strokeWidth = 2.dp) else Text("Create PDF")
                }
            }

            PdfMode.COMPRESS_PDF -> {
                SectionCard {
                    Text("Compress PDF (Raster Optimization)", fontWeight = FontWeight.Bold)
                    Button(
                        onClick = { pdfPicker.launch(arrayOf("application/pdf")) },
                        modifier = Modifier.fillMaxWidth(),
                    ) {
                        Text(if (pdfUri == null) "Pick PDF" else "Change PDF")
                    }
                    if (pdfUri != null) {
                        MutedCaption("Selected: $pdfName (${FileUtils.formatBytes(pdfSize)})")
                    }
                    Text("Image Quality: ${jpegQuality.roundToInt()}%")
                    Slider(value = jpegQuality, onValueChange = { jpegQuality = it }, valueRange = 25f..90f)
                    MutedCaption("Note: Re-renders pages as compressed JPEGs — best for scanned or image-heavy PDFs.")
                }

                Button(
                    onClick = {
                        val uri = pdfUri ?: return@Button
                        busy = true
                        statusMsg = null
                        isError = false
                        scope.launch {
                            try {
                                val out = withContext(Dispatchers.IO) {
                                    val tempIn = File.createTempFile("pdf_in_", ".pdf", context.cacheDir)
                                    try {
                                        context.contentResolver.openInputStream(uri)?.use { inp ->
                                            FileOutputStream(tempIn).use { o -> inp.copyTo(o) }
                                        } ?: error("Could not read PDF.")
                                        val pfd = android.os.ParcelFileDescriptor.open(
                                            tempIn,
                                            android.os.ParcelFileDescriptor.MODE_READ_ONLY
                                        )
                                        val renderer = PdfRenderer(pfd)
                                        val outDoc = PdfDocument()
                                        try {
                                            for (i in 0 until renderer.pageCount) {
                                                val page = renderer.openPage(i)
                                                val w = page.width
                                                val h = page.height
                                                val bmp = Bitmap.createBitmap(w, h, Bitmap.Config.ARGB_8888)
                                                bmp.eraseColor(Color.WHITE)
                                                page.render(bmp, null, null, PdfRenderer.Page.RENDER_MODE_FOR_DISPLAY)
                                                page.close()

                                                val baos = ByteArrayOutputStream()
                                                bmp.compress(Bitmap.CompressFormat.JPEG, jpegQuality.roundToInt(), baos)
                                                bmp.recycle()
                                                val jpgBytes = baos.toByteArray()
                                                val jpgBmp = BitmapFactory.decodeByteArray(jpgBytes, 0, jpgBytes.size)

                                                val info = PdfDocument.PageInfo.Builder(w, h, i + 1).create()
                                                val outPage = outDoc.startPage(info)
                                                outPage.canvas.drawBitmap(jpgBmp, 0f, 0f, null)
                                                outDoc.finishPage(outPage)
                                                jpgBmp.recycle()
                                            }
                                            val stem = FileUtils.safeBaseName(pdfName)
                                            val dest = FileUtils.uniqueCacheFile(context, "${stem}_compressed", "pdf")
                                            FileOutputStream(dest).use { outDoc.writeTo(it) }
                                            dest
                                        } finally {
                                            outDoc.close()
                                            renderer.close()
                                            pfd.close()
                                        }
                                    } finally {
                                        tempIn.delete()
                                    }
                                }
                                outputPdf = out
                                statusMsg = "Compressed: ${FileUtils.formatBytes(pdfSize)} → ${FileUtils.formatBytes(out.length())}"
                            } catch (e: Exception) {
                                isError = true
                                statusMsg = "Failed: ${e.message}"
                            } finally {
                                busy = false
                            }
                        }
                    },
                    enabled = pdfUri != null && !busy,
                    modifier = Modifier.fillMaxWidth(),
                ) {
                    if (busy) CircularProgressIndicator(strokeWidth = 2.dp) else Text("Compress PDF")
                }
            }

            PdfMode.PDF_TO_IMAGES -> {
                SectionCard {
                    Text("Export PDF Pages as PNG", fontWeight = FontWeight.Bold)
                    Button(
                        onClick = { pdfPicker.launch(arrayOf("application/pdf")) },
                        modifier = Modifier.fillMaxWidth(),
                    ) {
                        Text(if (pdfUri == null) "Pick PDF" else "Change PDF")
                    }
                    if (pdfUri != null) {
                        MutedCaption("Selected: $pdfName (${FileUtils.formatBytes(pdfSize)})")
                    }
                    MutedCaption("Saves each rendered page to Pictures/OmniTool-Output.")
                }

                Button(
                    onClick = {
                        val uri = pdfUri ?: return@Button
                        busy = true
                        statusMsg = null
                        isError = false
                        scope.launch {
                            try {
                                val count = withContext(Dispatchers.IO) {
                                    val tempIn = File.createTempFile("pdf_png_", ".pdf", context.cacheDir)
                                    try {
                                        context.contentResolver.openInputStream(uri)?.use { inp ->
                                            FileOutputStream(tempIn).use { o -> inp.copyTo(o) }
                                        } ?: error("Could not read PDF.")
                                        val pfd = android.os.ParcelFileDescriptor.open(
                                            tempIn,
                                            android.os.ParcelFileDescriptor.MODE_READ_ONLY
                                        )
                                        val renderer = PdfRenderer(pfd)
                                        try {
                                            val stem = FileUtils.safeBaseName(pdfName)
                                            for (i in 0 until renderer.pageCount) {
                                                val page = renderer.openPage(i)
                                                val scale = 2
                                                val bmp = Bitmap.createBitmap(page.width * scale, page.height * scale, Bitmap.Config.ARGB_8888)
                                                bmp.eraseColor(Color.WHITE)
                                                page.render(bmp, null, null, PdfRenderer.Page.RENDER_MODE_FOR_DISPLAY)
                                                page.close()
                                                val tmpImg = FileUtils.uniqueCacheFile(context, "${stem}_page_${i + 1}", "png")
                                                FileOutputStream(tmpImg).use { bmp.compress(Bitmap.CompressFormat.PNG, 100, it) }
                                                bmp.recycle()
                                                FileUtils.saveToPublicStorage(context, tmpImg, tmpImg.name, "image/png", isImage = true)
                                            }
                                            renderer.pageCount
                                        } finally {
                                            renderer.close()
                                            pfd.close()
                                        }
                                    } finally {
                                        tempIn.delete()
                                    }
                                }
                                statusMsg = "Exported $count PNG page(s) to Pictures/OmniTool-Output."
                            } catch (e: Exception) {
                                isError = true
                                statusMsg = "Failed: ${e.message}"
                            } finally {
                                busy = false
                            }
                        }
                    },
                    enabled = pdfUri != null && !busy,
                    modifier = Modifier.fillMaxWidth(),
                ) {
                    if (busy) CircularProgressIndicator(strokeWidth = 2.dp) else Text("Export Pages as PNG")
                }
            }
        }

        statusMsg?.let { StatusBanner(it, isError = isError) }

        outputPdf?.let { file ->
            SectionCard {
                Text("PDF Ready: ${file.name}", fontWeight = FontWeight.Bold)
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                ) {
                    Button(
                        onClick = {
                            scope.launch {
                                try {
                                    val loc = withContext(Dispatchers.IO) {
                                        FileUtils.saveToPublicStorage(context, file, file.name, "application/pdf", isImage = false)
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
                    ) {
                        Text("Save to Downloads")
                    }
                    OutlinedButton(
                        onClick = { FileUtils.shareFile(context, file, "application/pdf") },
                        modifier = Modifier.weight(1f),
                    ) {
                        Text("Share")
                    }
                }
            }
        }
    }
}
