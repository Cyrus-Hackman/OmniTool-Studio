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
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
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
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Slider
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalClipboardManager
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.AnnotatedString
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import com.omnitool.studio.data.ProcessingQueue
import com.omnitool.studio.ui.components.MutedCaption
import com.omnitool.studio.ui.components.SectionCard
import com.omnitool.studio.ui.components.StatusBanner
import com.omnitool.studio.util.FileUtils
import com.omnitool.studio.util.OfficeDocEngine
import com.tom_roush.pdfbox.android.PDFBoxResourceLoader
import com.tom_roush.pdfbox.multipdf.PDFMergerUtility
import com.tom_roush.pdfbox.pdmodel.PDDocument
import com.tom_roush.pdfbox.text.PDFTextStripper
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import java.io.ByteArrayOutputStream
import java.io.File
import java.io.FileOutputStream
import kotlin.math.min
import kotlin.math.roundToInt

private enum class PdfMode(val label: String) {
    MERGE("Merge"),
    SPLIT("Split / Extract"),
    ROTATE("Rotate"),
    COMPRESS("Compress"),
    IMG2PDF("Images → PDF"),
    PDF2PNG("PDF → PNG"),
    TEXT_META("Text & Info"),
}

private fun parsePageNumbers(spec: String, totalPages: Int): List<Int> {
    val clean = spec.trim().lowercase()
    if (clean.isEmpty() || clean == "all") return (1..totalPages).toList()
    val result = linkedSetOf<Int>()
    for (part in clean.split(",")) {
        val token = part.trim()
        if (token.contains("-")) {
            val bounds = token.split("-")
            if (bounds.size != 2) error("Invalid range: $token")
            val s = bounds[0].trim().toIntOrNull() ?: error("Invalid number in $token")
            val e = bounds[1].trim().toIntOrNull() ?: error("Invalid number in $token")
            if (s < 1 || e > totalPages || s > e) error("Range $token out of bounds (1–$totalPages)")
            for (p in s..e) result.add(p)
        } else {
            val p = token.toIntOrNull() ?: error("Invalid page: $token")
            if (p < 1 || p > totalPages) error("Page $p out of bounds (1–$totalPages)")
            result.add(p)
        }
    }
    return result.toList()
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
fun PdfToolScreen() {
    val context = LocalContext.current
    val clipboard = LocalClipboardManager.current
    val scope = rememberCoroutineScope()

    LaunchedEffect(Unit) {
        withContext(Dispatchers.IO) {
            PDFBoxResourceLoader.init(context.applicationContext)
        }
    }

    var mode by remember { mutableStateOf(PdfMode.MERGE) }
    var multiPdfUris by remember { mutableStateOf<List<Uri>>(emptyList()) }
    var imageUris by remember { mutableStateOf<List<Uri>>(emptyList()) }
    var pdfUri by remember { mutableStateOf<Uri?>(null) }
    var pdfName by remember { mutableStateOf("") }
    var pdfSize by remember { mutableStateOf(0L) }

    var pageSpec by remember { mutableStateOf("1-2") }
    var rotateDeg by remember { mutableIntStateOf(90) }
    var jpegQuality by remember { mutableFloatStateOf(60f) }
    var extractedText by remember { mutableStateOf("") }

    var busy by remember { mutableStateOf(false) }
    var statusMsg by remember { mutableStateOf<String?>(null) }
    var isError by remember { mutableStateOf(false) }
    var outputPdf by remember { mutableStateOf<File?>(null) }

    val multiPdfPicker = rememberLauncherForActivityResult(ActivityResultContracts.OpenMultipleDocuments()) { uris ->
        if (uris.isNotEmpty()) {
            multiPdfUris = uris
            outputPdf = null
            statusMsg = null
        }
    }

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
            extractedText = ""
        }
    }

    Column(
        modifier = Modifier
            .fillMaxSize()
            .verticalScroll(rememberScrollState())
            .padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        FlowRow(
            horizontalArrangement = Arrangement.spacedBy(6.dp),
            verticalArrangement = Arrangement.spacedBy(6.dp),
        ) {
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
            PdfMode.MERGE -> {
                SectionCard {
                    Text("Merge Multiple PDFs", fontWeight = FontWeight.Bold)
                    Button(
                        onClick = { multiPdfPicker.launch(arrayOf("application/pdf")) },
                        modifier = Modifier.fillMaxWidth(),
                    ) {
                        Text(if (multiPdfUris.isEmpty()) "Select 2+ PDF Files" else "Change PDFs (${multiPdfUris.size})")
                    }
                    if (multiPdfUris.isNotEmpty()) {
                        multiPdfUris.forEachIndexed { i, u ->
                            MutedCaption("${i + 1}. ${FileUtils.getFileName(context, u)}")
                        }
                    }
                }
                Button(
                    onClick = {
                        busy = true
                        isError = false
                        statusMsg = "Merging in queue…"
                        ProcessingQueue.enqueue(context, "Merge ${multiPdfUris.size} PDFs", "PDF Merger", "${multiPdfUris.size} PDFs", "application/pdf") { onProgress ->
                            val temps = mutableListOf<File>()
                            try {
                                val merger = PDFMergerUtility()
                                val dest = FileUtils.uniqueCacheFile(context, "merged_document", "pdf")
                                merger.destinationFileName = dest.absolutePath
                                multiPdfUris.forEachIndexed { idx, uri ->
                                    val t = File.createTempFile("merge_$idx", ".pdf", context.cacheDir)
                                    temps.add(t)
                                    context.contentResolver.openInputStream(uri)?.use { inp ->
                                        FileOutputStream(t).use { o -> inp.copyTo(o) }
                                    } ?: error("Could not read PDF ${idx + 1}")
                                    merger.addSource(t)
                                    onProgress((idx + 1).toFloat() / (multiPdfUris.size + 1))
                                }
                                merger.mergeDocuments(null)
                                outputPdf = dest
                                val msg = "Merged ${multiPdfUris.size} PDFs → ${dest.name} (${FileUtils.formatBytes(dest.length())})"
                                statusMsg = msg
                                busy = false
                                msg to dest
                            } finally {
                                temps.forEach { it.delete() }
                            }
                        }
                    },
                    enabled = multiPdfUris.size >= 2 && !busy,
                    modifier = Modifier.fillMaxWidth(),
                ) {
                    if (busy) CircularProgressIndicator(strokeWidth = 2.dp) else Text("Merge PDFs")
                }
            }

            PdfMode.SPLIT -> {
                SectionCard {
                    Text("Extract Pages / Split Range", fontWeight = FontWeight.Bold)
                    Button(onClick = { pdfPicker.launch(arrayOf("application/pdf")) }, modifier = Modifier.fillMaxWidth()) {
                        Text(if (pdfUri == null) "Pick PDF" else "Change: $pdfName")
                    }
                    OutlinedTextField(
                        value = pageSpec,
                        onValueChange = { pageSpec = it },
                        label = { Text("Pages (e.g. 1-3, 5 or multi: 1-2; 3-5)") },
                        modifier = Modifier.fillMaxWidth(),
                        singleLine = true,
                    )
                    MutedCaption("Use commas for one PDF, or semicolons (;) to split into multiple named PDFs.")
                }
                Button(
                    onClick = {
                        val uri = pdfUri ?: return@Button
                        busy = true
                        isError = false
                        scope.launch {
                            try {
                                val (lastOut, summary) = withContext(Dispatchers.IO) {
                                    context.contentResolver.openInputStream(uri)?.use { inp ->
                                        val src = PDDocument.load(inp)
                                        try {
                                            val groups = pageSpec.split(";").map { it.trim() }.filter { it.isNotEmpty() }
                                            if (groups.size > 1) {
                                                var last: File? = null
                                                val base = FileUtils.safeBaseName(pdfName)
                                                groups.forEachIndexed { idx, spec ->
                                                    val pages = parsePageNumbers(spec, src.numberOfPages)
                                                    val dst = PDDocument()
                                                    try {
                                                        for (pNum in pages) dst.addPage(src.getPage(pNum - 1))
                                                        val label = spec.replace("[^0-9,-]".toRegex(), "")
                                                        val dest = FileUtils.uniqueCacheFile(context, "${base}_part${idx + 1}_p${label}", "pdf")
                                                        dst.save(dest)
                                                        FileUtils.saveToPublicStorage(context, dest, dest.name, "application/pdf", isImage = false)
                                                        last = dest
                                                    } finally {
                                                        dst.close()
                                                    }
                                                }
                                                last to "Split into ${groups.size} named PDF(s) in Downloads/OmniTool-Output."
                                            } else {
                                                val pages = parsePageNumbers(pageSpec, src.numberOfPages)
                                                val dst = PDDocument()
                                                try {
                                                    for (pNum in pages) dst.addPage(src.getPage(pNum - 1))
                                                    val dest = FileUtils.uniqueCacheFile(context, "${FileUtils.safeBaseName(pdfName)}_extracted", "pdf")
                                                    dst.save(dest)
                                                    dest to "Extracted pages ($pageSpec) → ${dest.name} (${FileUtils.formatBytes(dest.length())})"
                                                } finally {
                                                    dst.close()
                                                }
                                            }
                                        } finally {
                                            src.close()
                                        }
                                    } ?: error("Could not read PDF.")
                                }
                                outputPdf = lastOut
                                statusMsg = summary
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
                    if (busy) CircularProgressIndicator(strokeWidth = 2.dp) else Text("Extract Pages")
                }
            }

            PdfMode.ROTATE -> {
                SectionCard {
                    Text("Rotate PDF Pages", fontWeight = FontWeight.Bold)
                    Button(onClick = { pdfPicker.launch(arrayOf("application/pdf")) }, modifier = Modifier.fillMaxWidth()) {
                        Text(if (pdfUri == null) "Pick PDF" else "Change: $pdfName")
                    }
                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        listOf(90, 180, 270).forEach { deg ->
                            FilterChip(selected = rotateDeg == deg, onClick = { rotateDeg = deg }, label = { Text("${deg}°") })
                        }
                    }
                }
                Button(
                    onClick = {
                        val uri = pdfUri ?: return@Button
                        busy = true
                        isError = false
                        scope.launch {
                            try {
                                val out = withContext(Dispatchers.IO) {
                                    context.contentResolver.openInputStream(uri)?.use { inp ->
                                        val doc = PDDocument.load(inp)
                                        try {
                                            for (i in 0 until doc.numberOfPages) {
                                                val page = doc.getPage(i)
                                                page.rotation = (page.rotation + rotateDeg) % 360
                                            }
                                            val dest = FileUtils.uniqueCacheFile(context, "${FileUtils.safeBaseName(pdfName)}_rotated", "pdf")
                                            doc.save(dest)
                                            dest
                                        } finally {
                                            doc.close()
                                        }
                                    } ?: error("Could not read PDF.")
                                }
                                outputPdf = out
                                statusMsg = "Rotated all pages ${rotateDeg}° → ${out.name}"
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
                    if (busy) CircularProgressIndicator(strokeWidth = 2.dp) else Text("Rotate PDF")
                }
            }

            PdfMode.COMPRESS -> {
                SectionCard {
                    Text("Compress PDF (Raster Optimization)", fontWeight = FontWeight.Bold)
                    Button(onClick = { pdfPicker.launch(arrayOf("application/pdf")) }, modifier = Modifier.fillMaxWidth()) {
                        Text(if (pdfUri == null) "Pick PDF" else "Change: $pdfName (${FileUtils.formatBytes(pdfSize)})")
                    }
                    Text("Image Quality: ${jpegQuality.roundToInt()}%")
                    Slider(value = jpegQuality, onValueChange = { jpegQuality = it }, valueRange = 25f..90f)
                }
                Button(
                    onClick = {
                        val uri = pdfUri ?: return@Button
                        busy = true
                        isError = false
                        scope.launch {
                            try {
                                val out = withContext(Dispatchers.IO) {
                                    val tempIn = File.createTempFile("pdf_in_", ".pdf", context.cacheDir)
                                    try {
                                        context.contentResolver.openInputStream(uri)?.use { inp ->
                                            FileOutputStream(tempIn).use { o -> inp.copyTo(o) }
                                        } ?: error("Could not read PDF.")
                                        val pfd = android.os.ParcelFileDescriptor.open(tempIn, android.os.ParcelFileDescriptor.MODE_READ_ONLY)
                                        val renderer = PdfRenderer(pfd)
                                        val outDoc = PdfDocument()
                                        try {
                                            for (i in 0 until renderer.pageCount) {
                                                val page = renderer.openPage(i)
                                                val pw = page.width
                                                val ph = page.height
                                                val bmp = Bitmap.createBitmap(pw, ph, Bitmap.Config.ARGB_8888)
                                                bmp.eraseColor(Color.WHITE)
                                                page.render(bmp, null, null, PdfRenderer.Page.RENDER_MODE_FOR_DISPLAY)
                                                page.close()
                                                val baos = ByteArrayOutputStream()
                                                bmp.compress(Bitmap.CompressFormat.JPEG, jpegQuality.roundToInt(), baos)
                                                bmp.recycle()
                                                val jpg = BitmapFactory.decodeByteArray(baos.toByteArray(), 0, baos.size())
                                                val info = PdfDocument.PageInfo.Builder(pw, ph, i + 1).create()
                                                val outPage = outDoc.startPage(info)
                                                outPage.canvas.drawBitmap(jpg, 0f, 0f, null)
                                                outDoc.finishPage(outPage)
                                                jpg.recycle()
                                            }
                                            val dest = FileUtils.uniqueCacheFile(context, "${FileUtils.safeBaseName(pdfName)}_compressed", "pdf")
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

            PdfMode.IMG2PDF -> {
                SectionCard {
                    Text("Images → Single PDF", fontWeight = FontWeight.Bold)
                    Button(onClick = { imgPicker.launch(arrayOf("image/*")) }, modifier = Modifier.fillMaxWidth()) {
                        Text(if (imageUris.isEmpty()) "Select Images" else "Change Images (${imageUris.size})")
                    }
                }
                Button(
                    onClick = {
                        busy = true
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
                                            val page = doc.startPage(PdfDocument.PageInfo.Builder(pageW, pageH, idx + 1).create())
                                            page.canvas.drawColor(Color.WHITE)
                                            val scale = min((pageW - margin * 2).toFloat() / bmp.width, (pageH - margin * 2).toFloat() / bmp.height)
                                            val dw = (bmp.width * scale).roundToInt()
                                            val dh = (bmp.height * scale).roundToInt()
                                            val left = (pageW - dw) / 2
                                            val top = (pageH - dh) / 2
                                            page.canvas.drawBitmap(bmp, null, Rect(left, top, left + dw, top + dh), null)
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
                                statusMsg = "Created ${out.name} (${imageUris.size} pages)"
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

            PdfMode.PDF2PNG -> {
                SectionCard {
                    Text("Export PDF Pages as PNG", fontWeight = FontWeight.Bold)
                    Button(onClick = { pdfPicker.launch(arrayOf("application/pdf")) }, modifier = Modifier.fillMaxWidth()) {
                        Text(if (pdfUri == null) "Pick PDF" else "Change: $pdfName")
                    }
                    MutedCaption("Saves each rendered page to Pictures/OmniTool-Output.")
                }
                Button(
                    onClick = {
                        val uri = pdfUri ?: return@Button
                        busy = true
                        isError = false
                        scope.launch {
                            try {
                                val count = withContext(Dispatchers.IO) {
                                    val tempIn = File.createTempFile("pdf_png_", ".pdf", context.cacheDir)
                                    try {
                                        context.contentResolver.openInputStream(uri)?.use { inp ->
                                            FileOutputStream(tempIn).use { o -> inp.copyTo(o) }
                                        } ?: error("Could not read PDF.")
                                        val pfd = android.os.ParcelFileDescriptor.open(tempIn, android.os.ParcelFileDescriptor.MODE_READ_ONLY)
                                        val renderer = PdfRenderer(pfd)
                                        try {
                                            val stem = FileUtils.safeBaseName(pdfName)
                                            for (i in 0 until renderer.pageCount) {
                                                val page = renderer.openPage(i)
                                                val bmp = Bitmap.createBitmap(page.width * 2, page.height * 2, Bitmap.Config.ARGB_8888)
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

            PdfMode.TEXT_META -> {
                SectionCard {
                    Text("Extract Text & Inspect Metadata", fontWeight = FontWeight.Bold)
                    Button(onClick = { pdfPicker.launch(arrayOf("application/pdf")) }, modifier = Modifier.fillMaxWidth()) {
                        Text(if (pdfUri == null) "Pick PDF" else "Change: $pdfName")
                    }
                }
                Button(
                    onClick = {
                        val uri = pdfUri ?: return@Button
                        busy = true
                        isError = false
                        scope.launch {
                            try {
                                val text = withContext(Dispatchers.IO) {
                                    context.contentResolver.openInputStream(uri)?.use { inp ->
                                        val doc = PDDocument.load(inp)
                                        try {
                                            val info = doc.documentInformation
                                            val header = buildString {
                                                appendLine("File: $pdfName | Pages: ${doc.numberOfPages} | Encrypted: ${doc.isEncrypted}")
                                                appendLine("Title: ${info.title ?: "—"} | Author: ${info.author ?: "—"}")
                                                appendLine("Creator: ${info.creator ?: "—"} | Producer: ${info.producer ?: "—"}")
                                                appendLine("────────────────────────")
                                            }
                                            val body = PDFTextStripper().getText(doc).trim()
                                            header + body.ifEmpty { "(No selectable text found — scanned/image PDF.)" }
                                        } finally {
                                            doc.close()
                                        }
                                    } ?: error("Could not read PDF.")
                                }
                                extractedText = text
                                statusMsg = "Extracted text & metadata successfully."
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
                    if (busy) CircularProgressIndicator(strokeWidth = 2.dp) else Text("Extract Text & Info")
                }
                if (extractedText.isNotEmpty()) {
                    SectionCard {
                        Row(modifier = Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                            OutlinedButton(
                                onClick = { clipboard.setText(AnnotatedString(extractedText)) },
                                modifier = Modifier.weight(1f),
                            ) {
                                Text("Copy Text")
                            }
                            Button(
                                onClick = {
                                    scope.launch {
                                        try {
                                            val loc = withContext(Dispatchers.IO) {
                                                val dest = FileUtils.uniqueCacheFile(context, "${FileUtils.safeBaseName(pdfName)}_converted", "docx")
                                                OfficeDocEngine.writeTextToDocx(extractedText, dest)
                                                FileUtils.saveToPublicStorage(
                                                    context,
                                                    dest,
                                                    dest.name,
                                                    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                                                    isImage = false,
                                                )
                                            }
                                            isError = false
                                            statusMsg = "Saved Word (.docx) to $loc"
                                        } catch (e: Exception) {
                                            isError = true
                                            statusMsg = "DOCX export failed: ${e.message}"
                                        }
                                    }
                                },
                                modifier = Modifier.weight(1f),
                            ) {
                                Text("Save .docx")
                            }
                        }
                        Text(extractedText)
                    }
                }
            }
        }

        statusMsg?.let { StatusBanner(it, isError = isError) }

        outputPdf?.let { file ->
            SectionCard {
                Text("PDF Ready: ${file.name}", fontWeight = FontWeight.Bold)
                Row(modifier = Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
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
                    ) { Text("Save to Downloads") }
                    OutlinedButton(
                        onClick = { FileUtils.shareFile(context, file, "application/pdf") },
                        modifier = Modifier.weight(1f),
                    ) { Text("Share") }
                }
            }
        }
    }
}
