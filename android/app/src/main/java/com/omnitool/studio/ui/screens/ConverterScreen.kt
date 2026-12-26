package com.omnitool.studio.ui.screens

import android.graphics.Color
import android.graphics.Paint
import android.graphics.pdf.PdfDocument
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
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import com.omnitool.studio.OmniScreen
import com.omnitool.studio.data.ProcessingQueue
import com.omnitool.studio.ui.components.MutedCaption
import com.omnitool.studio.ui.components.SectionCard
import com.omnitool.studio.ui.components.StatusBanner
import com.omnitool.studio.util.FileUtils
import com.omnitool.studio.util.OfficeDocEngine
import kotlinx.coroutines.launch
import java.io.File
import java.io.FileOutputStream

private enum class DocTarget(val label: String, val ext: String, val mime: String) {
    PDF("PDF (.pdf)", "pdf", "application/pdf"),
    DOCX("Word (.docx)", "docx", "application/vnd.openxmlformats-officedocument.wordprocessingml.document"),
    HTML("HTML (.html)", "html", "text/html"),
    TXT("TXT (.txt)", "txt", "text/plain"),
}

private fun escapeHtml(s: String): String =
    s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")

private fun writeTextToPdf(text: String, dest: File) {
    val doc = PdfDocument()
    val pageW = 595
    val pageH = 842
    val margin = 40f
    val paint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        color = Color.BLACK
        textSize = 10.5f
    }
    val lineHeight = 15f
    val maxLinesPerPage = ((pageH - margin * 2) / lineHeight).toInt()
    val maxChars = 84
    val wrapped = mutableListOf<String>()
    text.lines().forEach { line ->
        if (line.length <= maxChars) {
            wrapped.add(line)
        } else {
            var remaining = line
            while (remaining.length > maxChars) {
                val split = remaining.lastIndexOf(' ', maxChars).takeIf { it > 20 } ?: maxChars
                wrapped.add(remaining.substring(0, split))
                remaining = remaining.substring(split).trimStart()
            }
            if (remaining.isNotEmpty()) wrapped.add(remaining)
        }
    }
    if (wrapped.isEmpty()) wrapped.add("")

    try {
        var idx = 0
        var pageNum = 1
        while (idx < wrapped.size) {
            val page = doc.startPage(PdfDocument.PageInfo.Builder(pageW, pageH, pageNum).create())
            val canvas = page.canvas
            canvas.drawColor(Color.WHITE)
            var y = margin + lineHeight
            var count = 0
            while (idx < wrapped.size && count < maxLinesPerPage) {
                canvas.drawText(wrapped[idx], margin, y, paint)
                y += lineHeight
                idx++
                count++
            }
            doc.finishPage(page)
            pageNum++
        }
        FileOutputStream(dest).use { doc.writeTo(it) }
    } finally {
        doc.close()
    }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
fun ConverterScreen(onOpenScreen: (OmniScreen) -> Unit) {
    val context = LocalContext.current
    val scope = rememberCoroutineScope()

    var docUris by remember { mutableStateOf<List<Uri>>(emptyList()) }
    var target by remember { mutableStateOf(DocTarget.PDF) }
    var busy by remember { mutableStateOf(false) }
    var statusMsg by remember { mutableStateOf<String?>(null) }
    var isError by remember { mutableStateOf(false) }

    val picker = rememberLauncherForActivityResult(ActivityResultContracts.OpenMultipleDocuments()) { uris ->
        if (uris.isNotEmpty()) {
            docUris = uris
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
            Text("Universal Bulk Document Converter", fontWeight = FontWeight.Bold)
            MutedCaption("Convert DOCX, XLSX, PPTX, ODT, ODS, ODP, RTF, TXT, MD, HTML, and CSV in bulk to PDF, DOCX, HTML, or TXT.")
            Button(onClick = { picker.launch(arrayOf("*/*")) }, modifier = Modifier.fillMaxWidth()) {
                Text(if (docUris.isEmpty()) "Select Documents (Multi-Select)" else "Change Documents (${docUris.size})")
            }
            FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                DocTarget.entries.forEach { t ->
                    FilterChip(selected = target == t, onClick = { target = t }, label = { Text(t.label) })
                }
            }
            Button(
                onClick = {
                    busy = true
                    isError = false
                    statusMsg = "Converting ${docUris.size} document(s) in queue…"
                    val batch = docUris
                    val tgt = target
                    ProcessingQueue.enqueue(
                        context = context,
                        title = "Bulk Convert ${batch.size} doc(s) → ${tgt.ext.uppercase()}",
                        toolName = "File Converter",
                        inputName = "${batch.size} docs",
                        mimeType = tgt.mime,
                    ) { onProgress ->
                        var ok = 0
                        batch.forEachIndexed { idx, uri ->
                            try {
                                val name = FileUtils.getFileName(context, uri)
                                val rawBytes = context.contentResolver.openInputStream(uri)?.use { it.readBytes() }
                                    ?: error("Could not read $name")
                                val stem = FileUtils.safeBaseName(name)
                                val ext = name.substringAfterLast('.', "").lowercase()
                                val plain = when (ext) {
                                    "docx" -> OfficeDocEngine.extractDocxText(rawBytes)
                                    "xlsx" -> OfficeDocEngine.extractXlsxText(rawBytes)
                                    "pptx" -> OfficeDocEngine.extractPptxText(rawBytes)
                                    "odt", "ods", "odp" -> OfficeDocEngine.extractOdfText(rawBytes)
                                    "rtf" -> OfficeDocEngine.extractRtfText(rawBytes)
                                    "html", "htm" -> rawBytes.toString(Charsets.UTF_8)
                                        .replace(Regex("<[^>]*>"), " ")
                                        .replace(Regex("\\s+"), " ")
                                        .trim()
                                    else -> rawBytes.toString(Charsets.UTF_8)
                                }
                                val dest = FileUtils.uniqueCacheFile(context, stem, tgt.ext)
                                when (tgt) {
                                    DocTarget.PDF -> writeTextToPdf(plain, dest)
                                    DocTarget.DOCX -> OfficeDocEngine.writeTextToDocx(plain, dest)
                                    DocTarget.TXT -> dest.writeText(plain, Charsets.UTF_8)
                                    DocTarget.HTML -> {
                                        val body = if (ext == "csv" || ext == "xlsx") {
                                            val delim = if (ext == "xlsx") "\t" else ","
                                            val rows = plain.lines().filter { it.isNotBlank() }.joinToString("") { line ->
                                                "<tr>" + line.split(delim).joinToString("") { "<td>${escapeHtml(it.trim())}</td>" } + "</tr>"
                                            }
                                            "<table border='1' cellspacing='0' cellpadding='4'>$rows</table>"
                                        } else {
                                            "<pre style='white-space:pre-wrap;font-family:sans-serif;'>${escapeHtml(plain)}</pre>"
                                        }
                                        dest.writeText("<!DOCTYPE html><html><head><meta charset='utf-8'><title>${escapeHtml(stem)}</title></head><body>$body</body></html>", Charsets.UTF_8)
                                    }
                                }
                                FileUtils.saveToPublicStorage(context, dest, dest.name, tgt.mime, isImage = false)
                                ok++
                            } catch (_: Exception) {
                                // Isolate per-file failure so remaining batch finishes
                            }
                            onProgress((idx + 1).toFloat() / batch.size)
                        }
                        val summary = "Converted $ok/${batch.size} doc(s) to ${tgt.ext.uppercase()} (saved to Downloads/OmniTool-Output)."
                        scope.launch {
                            statusMsg = summary
                            busy = false
                        }
                        summary to null
                    }
                },
                enabled = docUris.isNotEmpty() && !busy,
                modifier = Modifier.fillMaxWidth(),
            ) {
                if (busy) CircularProgressIndicator(strokeWidth = 2.dp) else Text("Convert All Documents")
            }
        }

        statusMsg?.let { StatusBanner(it, isError = isError) }

        SectionCard {
            Text("Other Category Converters", fontWeight = FontWeight.Bold)
            Row(modifier = Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                Button(onClick = { onOpenScreen(OmniScreen.IMAGE) }, modifier = Modifier.weight(1f)) { Text("Images") }
                Button(onClick = { onOpenScreen(OmniScreen.PDF) }, modifier = Modifier.weight(1f)) { Text("PDF Tools") }
                Button(onClick = { onOpenScreen(OmniScreen.ARCHIVE) }, modifier = Modifier.weight(1f)) { Text("Archives") }
            }
            Row(modifier = Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                Button(onClick = { onOpenScreen(OmniScreen.AUDIO) }, modifier = Modifier.weight(1f)) { Text("Audio") }
                Button(onClick = { onOpenScreen(OmniScreen.VIDEO) }, modifier = Modifier.weight(1f)) { Text("Video / GIF") }
            }
        }
    }
}
