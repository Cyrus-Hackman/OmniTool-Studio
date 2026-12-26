package com.omnitool.studio.ui.screens

import android.net.Uri
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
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
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalClipboardManager
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.AnnotatedString
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import com.omnitool.studio.OmniScreen
import com.omnitool.studio.ui.components.MutedCaption
import com.omnitool.studio.ui.components.SectionCard
import com.omnitool.studio.ui.components.StatusBanner
import com.omnitool.studio.util.FileUtils
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import java.io.FileOutputStream
import java.security.MessageDigest
import kotlin.math.roundToInt

private enum class UtilTab(val label: String) {
    HUB("More Tools"),
    DUPLICATES("Duplicate Finder"),
    RENAME("Batch Renamer"),
    SPLIT_JOIN("Split & Join"),
    METADATA("File Metadata"),
    COLOR("Color Picker"),
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
fun UtilitiesScreen(onOpenScreen: (OmniScreen) -> Unit) {
    val context = LocalContext.current
    val clipboard = LocalClipboardManager.current
    val scope = rememberCoroutineScope()

    var tab by remember { mutableStateOf(UtilTab.HUB) }

    // Duplicate Finder
    var dupGroups by remember { mutableStateOf<List<List<String>>>(emptyList()) }
    var statusMsg by remember { mutableStateOf<String?>(null) }
    var isError by remember { mutableStateOf(false) }

    // Batch Renamer
    var renameUris by remember { mutableStateOf<List<Uri>>(emptyList()) }
    var prefix by remember { mutableStateOf("omnitool_") }
    var suffix by remember { mutableStateOf("") }

    // Generic File Metadata Inspector
    var metaReport by remember { mutableStateOf<String?>(null) }

    // Splitter / Joiner
    var splitUri by remember { mutableStateOf<Uri?>(null) }
    var splitName by remember { mutableStateOf("") }
    var chunkMb by remember { mutableIntStateOf(5) }
    var joinUris by remember { mutableStateOf<List<Uri>>(emptyList()) }

    // Color Picker
    var red by remember { mutableFloatStateOf(99f) }
    var green by remember { mutableFloatStateOf(102f) }
    var blue by remember { mutableFloatStateOf(241f) }

    val dupPicker = rememberLauncherForActivityResult(ActivityResultContracts.OpenMultipleDocuments()) { uris ->
        if (uris.isNotEmpty()) {
            statusMsg = "Hashing ${uris.size} file(s)…"
            isError = false
            scope.launch {
                val groups = withContext(Dispatchers.IO) {
                    val map = linkedMapOf<String, MutableList<String>>()
                    val buf = ByteArray(64 * 1024)
                    uris.forEach { uri ->
                        val md = MessageDigest.getInstance("SHA-256")
                        context.contentResolver.openInputStream(uri)?.use { inp ->
                            while (true) {
                                val r = inp.read(buf)
                                if (r <= 0) break
                                md.update(buf, 0, r)
                            }
                        }
                        val hex = md.digest().joinToString("") { "%02x".format(it) }
                        map.getOrPut(hex) { mutableListOf() }.add(FileUtils.getFileName(context, uri))
                    }
                    map.values.filter { it.size > 1 }
                }
                dupGroups = groups
                statusMsg = if (groups.isEmpty()) "No duplicate files found." else "Found ${groups.size} duplicate group(s) (never auto-deleted)."
            }
        }
    }

    val renamePicker = rememberLauncherForActivityResult(ActivityResultContracts.OpenMultipleDocuments()) { uris ->
        if (uris.isNotEmpty()) renameUris = uris
    }

    val splitPicker = rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()) { uri ->
        if (uri != null) {
            splitUri = uri
            splitName = FileUtils.getFileName(context, uri)
        }
    }

    val joinPicker = rememberLauncherForActivityResult(ActivityResultContracts.OpenMultipleDocuments()) { uris ->
        if (uris.isNotEmpty()) joinUris = uris
    }

    val metaPicker = rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()) { uri ->
        if (uri != null) {
            statusMsg = "Inspecting metadata…"
            isError = false
            scope.launch {
                val report = withContext(Dispatchers.IO) {
                    val name = FileUtils.getFileName(context, uri)
                    val mime = context.contentResolver.getType(uri) ?: "unknown"
                    val size = FileUtils.getFileSize(context, uri)
                    val md = MessageDigest.getInstance("SHA-256")
                    val magic = ByteArray(16)
                    var magicLen = 0
                    val buf = ByteArray(64 * 1024)
                    context.contentResolver.openInputStream(uri)?.use { inp ->
                        var first = true
                        while (true) {
                            val r = inp.read(buf)
                            if (r <= 0) break
                            if (first) {
                                magicLen = minOf(r, 16)
                                buf.copyInto(magic, 0, 0, magicLen)
                                first = false
                            }
                            md.update(buf, 0, r)
                        }
                    }
                    val magicHex = magic.take(magicLen).joinToString(" ") { "%02X".format(it) }
                    val sha256 = md.digest().joinToString("") { "%02x".format(it) }
                    val ext = name.substringAfterLast('.', "(none)")
                    buildString {
                        appendLine("Name: $name")
                        appendLine("Extension: $ext")
                        appendLine("MIME Type: $mime")
                        appendLine("Size: ${FileUtils.formatBytes(size)} ($size bytes)")
                        appendLine("Header (first $magicLen bytes): $magicHex")
                        appendLine("SHA-256: $sha256")
                    }
                }
                metaReport = report
                statusMsg = null
            }
        }
    }

    Column(
        modifier = Modifier
            .fillMaxSize()
            .verticalScroll(rememberScrollState())
            .padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
            UtilTab.entries.forEach { t ->
                FilterChip(selected = tab == t, onClick = { tab = t; statusMsg = null }, label = { Text(t.label) })
            }
        }

        when (tab) {
            UtilTab.HUB -> {
                SectionCard {
                    Text("Built-in Utilities", fontWeight = FontWeight.Bold)
                    Row(modifier = Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        Button(onClick = { onOpenScreen(OmniScreen.CHECKSUM) }, modifier = Modifier.weight(1f)) { Text("Checksums") }
                        Button(onClick = { onOpenScreen(OmniScreen.QR) }, modifier = Modifier.weight(1f)) { Text("QR Generator") }
                    }
                    Row(modifier = Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        Button(onClick = { onOpenScreen(OmniScreen.TEXT) }, modifier = Modifier.weight(1f)) { Text("Text Utils") }
                        Button(onClick = { onOpenScreen(OmniScreen.FILE_MANAGER) }, modifier = Modifier.weight(1f)) { Text("Folder Analyzer") }
                    }
                }
            }

            UtilTab.DUPLICATES -> {
                SectionCard {
                    Text("SHA-256 Duplicate Finder", fontWeight = FontWeight.Bold)
                    MutedCaption("Pick multiple files to detect exact byte-for-byte duplicates. Never deletes automatically.")
                    Button(onClick = { dupPicker.launch(arrayOf("*/*")) }, modifier = Modifier.fillMaxWidth()) {
                        Text("Select Files to Scan")
                    }
                }
                dupGroups.forEachIndexed { idx, names ->
                    SectionCard {
                        Text("Duplicate Group #${idx + 1}", fontWeight = FontWeight.Bold)
                        names.forEach { MutedCaption("• $it") }
                    }
                }
            }

            UtilTab.RENAME -> {
                SectionCard {
                    Text("Batch Renamer (Copies to Downloads)", fontWeight = FontWeight.Bold)
                    Button(onClick = { renamePicker.launch(arrayOf("*/*")) }, modifier = Modifier.fillMaxWidth()) {
                        Text(if (renameUris.isEmpty()) "Select Files" else "Selected (${renameUris.size})")
                    }
                    OutlinedTextField(value = prefix, onValueChange = { prefix = it }, label = { Text("Prefix") }, modifier = Modifier.fillMaxWidth(), singleLine = true)
                    OutlinedTextField(value = suffix, onValueChange = { suffix = it }, label = { Text("Suffix") }, modifier = Modifier.fillMaxWidth(), singleLine = true)
                    if (renameUris.isNotEmpty()) {
                        Text("Preview (Before → After)", fontWeight = FontWeight.SemiBold)
                        renameUris.take(25).forEachIndexed { idx, uri ->
                            val orig = FileUtils.getFileName(context, uri)
                            val stem = orig.substringBeforeLast('.', orig)
                            val ext = orig.substringAfterLast('.', "")
                            val num = "%03d".format(idx + 1)
                            val newName = if (ext.isNotEmpty()) "$prefix${stem}_${suffix}$num.$ext" else "$prefix${stem}_${suffix}$num"
                            MutedCaption("$orig  →  $newName")
                        }
                        if (renameUris.size > 25) {
                            MutedCaption("…and ${renameUris.size - 25} more file(s).")
                        }
                    }
                    Button(
                        onClick = {
                            scope.launch {
                                val count = withContext(Dispatchers.IO) {
                                    var saved = 0
                                    renameUris.forEachIndexed { idx, uri ->
                                        val orig = FileUtils.getFileName(context, uri)
                                        val stem = orig.substringBeforeLast('.', orig)
                                        val ext = orig.substringAfterLast('.', "")
                                        val num = "%03d".format(idx + 1)
                                        val newName = if (ext.isNotEmpty()) "$prefix${stem}_${suffix}$num.$ext" else "$prefix${stem}_${suffix}$num"
                                        val tmp = FileUtils.uniqueCacheFile(context, "ren_${idx}", ext.ifEmpty { "bin" })
                                        context.contentResolver.openInputStream(uri)?.use { inp -> FileOutputStream(tmp).use { o -> inp.copyTo(o) } }
                                        FileUtils.saveToPublicStorage(context, tmp, newName, "application/octet-stream", isImage = false)
                                        tmp.delete()
                                        saved++
                                    }
                                    saved
                                }
                                isError = false
                                statusMsg = "Saved $count renamed copy/copies to Downloads/OmniTool-Output."
                            }
                        },
                        enabled = renameUris.isNotEmpty(),
                        modifier = Modifier.fillMaxWidth(),
                    ) { Text("Save Renamed Copies") }
                }
            }

            UtilTab.SPLIT_JOIN -> {
                SectionCard {
                    Text("Split File into Chunks", fontWeight = FontWeight.Bold)
                    Button(onClick = { splitPicker.launch(arrayOf("*/*")) }, modifier = Modifier.fillMaxWidth()) {
                        Text(if (splitUri == null) "Pick File to Split" else "Change: $splitName")
                    }
                    Text("Chunk Size: ${chunkMb} MB")
                    Slider(value = chunkMb.toFloat(), onValueChange = { chunkMb = it.roundToInt().coerceAtLeast(1) }, valueRange = 1f..50f)
                    Button(
                        onClick = {
                            val uri = splitUri ?: return@Button
                            scope.launch {
                                try {
                                    val parts = withContext(Dispatchers.IO) {
                                        val chunkBytes = chunkMb * 1024 * 1024
                                        val buf = ByteArray(64 * 1024)
                                        var partIdx = 1
                                        context.contentResolver.openInputStream(uri)?.use { inp ->
                                            var currentFile = FileUtils.uniqueCacheFile(context, "${FileUtils.safeBaseName(splitName)}.part%03d".format(partIdx), "bin")
                                            var fos = FileOutputStream(currentFile)
                                            var written = 0
                                            while (true) {
                                                val r = inp.read(buf)
                                                if (r <= 0) break
                                                fos.write(buf, 0, r)
                                                written += r
                                                if (written >= chunkBytes) {
                                                    fos.close()
                                                    FileUtils.saveToPublicStorage(context, currentFile, currentFile.name, "application/octet-stream", isImage = false)
                                                    currentFile.delete()
                                                    partIdx++
                                                    currentFile = FileUtils.uniqueCacheFile(context, "${FileUtils.safeBaseName(splitName)}.part%03d".format(partIdx), "bin")
                                                    fos = FileOutputStream(currentFile)
                                                    written = 0
                                                }
                                            }
                                            fos.close()
                                            if (written > 0) {
                                                FileUtils.saveToPublicStorage(context, currentFile, currentFile.name, "application/octet-stream", isImage = false)
                                            } else {
                                                partIdx--
                                            }
                                            currentFile.delete()
                                        }
                                        partIdx
                                    }
                                    isError = false
                                    statusMsg = "Split into $parts chunk(s) in Downloads/OmniTool-Output."
                                } catch (e: Exception) {
                                    isError = true
                                    statusMsg = "Split failed: ${e.message}"
                                }
                            }
                        },
                        enabled = splitUri != null,
                        modifier = Modifier.fillMaxWidth(),
                    ) { Text("Split File") }
                }

                SectionCard {
                    Text("Join Split Parts", fontWeight = FontWeight.Bold)
                    Button(onClick = { joinPicker.launch(arrayOf("*/*")) }, modifier = Modifier.fillMaxWidth()) {
                        Text(if (joinUris.isEmpty()) "Select Parts in Order" else "Selected ${joinUris.size} part(s)")
                    }
                    Button(
                        onClick = {
                            scope.launch {
                                try {
                                    val size = withContext(Dispatchers.IO) {
                                        val dest = FileUtils.uniqueCacheFile(context, "rejoined_file", "bin")
                                        FileOutputStream(dest).use { out ->
                                            joinUris.forEach { uri ->
                                                context.contentResolver.openInputStream(uri)?.use { inp -> inp.copyTo(out) }
                                            }
                                        }
                                        val sz = dest.length()
                                        FileUtils.saveToPublicStorage(context, dest, dest.name, "application/octet-stream", isImage = false)
                                        dest.delete()
                                        sz
                                    }
                                    isError = false
                                    statusMsg = "Joined ${joinUris.size} part(s) (${FileUtils.formatBytes(size)}) → Downloads/OmniTool-Output."
                                } catch (e: Exception) {
                                    isError = true
                                    statusMsg = "Join failed: ${e.message}"
                                }
                            }
                        },
                        enabled = joinUris.size >= 2,
                        modifier = Modifier.fillMaxWidth(),
                    ) { Text("Join Parts") }
                }
            }

            UtilTab.METADATA -> {
                SectionCard {
                    Text("Generic File Metadata Inspector", fontWeight = FontWeight.Bold)
                    MutedCaption("Inspect MIME type, exact byte size, magic header bytes, and SHA-256 checksum for any file.")
                    Button(onClick = { metaPicker.launch(arrayOf("*/*")) }, modifier = Modifier.fillMaxWidth()) {
                        Text("Pick File to Inspect")
                    }
                }
                metaReport?.let { rep ->
                    SectionCard {
                        Text(rep, fontFamily = FontFamily.Monospace)
                        OutlinedButton(onClick = { clipboard.setText(AnnotatedString(rep)) }) {
                            Text("Copy Report")
                        }
                    }
                }
            }

            UtilTab.COLOR -> {
                val r = red.roundToInt()
                val g = green.roundToInt()
                val b = blue.roundToInt()
                val hex = "#%02X%02X%02X".format(r, g, b)
                SectionCard {
                    Text("Color Picker", fontWeight = FontWeight.Bold)
                    Box(
                        modifier = Modifier
                            .fillMaxWidth()
                            .height(84.dp)
                            .clip(RoundedCornerShape(12.dp))
                            .background(Color(r, g, b)),
                    )
                    Text("HEX: $hex  •  RGB($r, $g, $b)", fontFamily = FontFamily.Monospace)
                    Text("Red: $r"); Slider(value = red, onValueChange = { red = it }, valueRange = 0f..255f)
                    Text("Green: $g"); Slider(value = green, onValueChange = { green = it }, valueRange = 0f..255f)
                    Text("Blue: $b"); Slider(value = blue, onValueChange = { blue = it }, valueRange = 0f..255f)
                    Row(modifier = Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        OutlinedButton(onClick = { clipboard.setText(AnnotatedString(hex)) }, modifier = Modifier.weight(1f)) { Text("Copy HEX") }
                        OutlinedButton(onClick = { clipboard.setText(AnnotatedString("rgb($r, $g, $b)")) }, modifier = Modifier.weight(1f)) { Text("Copy RGB") }
                    }
                }
            }
        }

        statusMsg?.let { StatusBanner(it, isError = isError) }
    }
}
