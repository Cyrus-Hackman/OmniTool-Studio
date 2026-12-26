package com.omnitool.studio.ui.screens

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
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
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
import java.util.zip.Deflater
import java.util.zip.ZipEntry
import java.util.zip.ZipInputStream
import java.util.zip.ZipOutputStream

private enum class ZipMode(val label: String) {
    CREATE("Create ZIP"),
    EXTRACT("Extract ZIP"),
}

@Composable
fun ArchiveToolScreen() {
    val context = LocalContext.current
    val scope = rememberCoroutineScope()

    var mode by remember { mutableStateOf(ZipMode.CREATE) }
    var fileUris by remember { mutableStateOf<List<Uri>>(emptyList()) }
    var zipUri by remember { mutableStateOf<Uri?>(null) }
    var zipName by remember { mutableStateOf("") }
    var level by remember { mutableIntStateOf(Deflater.DEFAULT_COMPRESSION) }

    var busy by remember { mutableStateOf(false) }
    var statusMsg by remember { mutableStateOf<String?>(null) }
    var isError by remember { mutableStateOf(false) }
    var outputZip by remember { mutableStateOf<File?>(null) }

    val multiPicker = rememberLauncherForActivityResult(ActivityResultContracts.OpenMultipleDocuments()) { uris ->
        if (uris.isNotEmpty()) {
            fileUris = uris
            outputZip = null
            statusMsg = null
        }
    }

    val zipPicker = rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()) { uri ->
        if (uri != null) {
            zipUri = uri
            zipName = FileUtils.getFileName(context, uri)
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
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            ZipMode.entries.forEach { m ->
                FilterChip(
                    selected = mode == m,
                    onClick = {
                        mode = m
                        statusMsg = null
                        outputZip = null
                    },
                    label = { Text(m.label) },
                )
            }
        }

        if (mode == ZipMode.CREATE) {
            SectionCard {
                Text("Select Files to Compress", fontWeight = FontWeight.Bold)
                Button(
                    onClick = { multiPicker.launch(arrayOf("*/*")) },
                    modifier = Modifier.fillMaxWidth(),
                ) {
                    Text(if (fileUris.isEmpty()) "Choose Files" else "Change Files (${fileUris.size})")
                }
                Text("Compression Level")
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    listOf(
                        Deflater.BEST_SPEED to "Fast",
                        Deflater.DEFAULT_COMPRESSION to "Balanced",
                        Deflater.BEST_COMPRESSION to "Maximum",
                    ).forEach { (lvl, lbl) ->
                        FilterChip(
                            selected = level == lvl,
                            onClick = { level = lvl },
                            label = { Text(lbl) },
                        )
                    }
                }
            }

            Button(
                onClick = {
                    busy = true
                    statusMsg = null
                    isError = false
                    scope.launch {
                        try {
                            val (outFile, totalIn) = withContext(Dispatchers.IO) {
                                val dest = FileUtils.uniqueCacheFile(context, "omnitool_archive", "zip")
                                var origBytes = 0L
                                val usedNames = mutableSetOf<String>()
                                ZipOutputStream(FileOutputStream(dest)).use { zos ->
                                    zos.setLevel(level)
                                    fileUris.forEach { uri ->
                                        var name = FileUtils.getFileName(context, uri)
                                        if (!usedNames.add(name)) {
                                            val stem = name.substringBeforeLast('.', name)
                                            val ext = name.substringAfterLast('.', "")
                                            var idx = 1
                                            while (!usedNames.add(if (ext.isNotEmpty()) "${stem}_$idx.$ext" else "${stem}_$idx")) {
                                                idx++
                                            }
                                            name = if (ext.isNotEmpty()) "${stem}_$idx.$ext" else "${stem}_$idx"
                                        }
                                        zos.putNextEntry(ZipEntry(name))
                                        context.contentResolver.openInputStream(uri)?.use { inp ->
                                            origBytes += inp.copyTo(zos)
                                        }
                                        zos.closeEntry()
                                    }
                                }
                                dest to origBytes
                            }
                            outputZip = outFile
                            statusMsg = "Created ${outFile.name}: ${FileUtils.formatBytes(totalIn)} → ${FileUtils.formatBytes(outFile.length())}"
                        } catch (e: Exception) {
                            isError = true
                            statusMsg = "Failed: ${e.message}"
                        } finally {
                            busy = false
                        }
                    }
                },
                enabled = fileUris.isNotEmpty() && !busy,
                modifier = Modifier.fillMaxWidth(),
            ) {
                if (busy) CircularProgressIndicator(strokeWidth = 2.dp) else Text("Create ZIP")
            }
        } else {
            SectionCard {
                Text("Select a ZIP Archive", fontWeight = FontWeight.Bold)
                Button(
                    onClick = { zipPicker.launch(arrayOf("application/zip", "application/x-zip-compressed", "*/*")) },
                    modifier = Modifier.fillMaxWidth(),
                ) {
                    Text(if (zipUri == null) "Choose ZIP File" else "Change: $zipName")
                }
                MutedCaption("Extracts files safely with Zip-Slip path validation to Downloads/OmniTool-Output.")
            }

            Button(
                onClick = {
                    val uri = zipUri ?: return@Button
                    busy = true
                    statusMsg = null
                    isError = false
                    scope.launch {
                        try {
                            val count = withContext(Dispatchers.IO) {
                                val tempDir = File(context.cacheDir, "zip_extract_${System.currentTimeMillis()}")
                                tempDir.mkdirs()
                                val canonicalRoot = tempDir.canonicalPath + File.separator
                                var extracted = 0
                                try {
                                    context.contentResolver.openInputStream(uri)?.use { inp ->
                                        ZipInputStream(inp).use { zis ->
                                            var entry = zis.nextEntry
                                            while (entry != null) {
                                                if (!entry.isDirectory) {
                                                    val candidate = File(tempDir, entry.name)
                                                    if (!candidate.canonicalPath.startsWith(canonicalRoot)) {
                                                        error("Unsafe archive path blocked: ${entry.name}")
                                                    }
                                                    candidate.parentFile?.mkdirs()
                                                    FileOutputStream(candidate).use { out ->
                                                        zis.copyTo(out)
                                                    }
                                                    FileUtils.saveToPublicStorage(
                                                        context,
                                                        candidate,
                                                        candidate.name,
                                                        "application/octet-stream",
                                                        isImage = false,
                                                    )
                                                    extracted++
                                                }
                                                zis.closeEntry()
                                                entry = zis.nextEntry
                                            }
                                        }
                                    } ?: error("Could not read archive.")
                                    extracted
                                } finally {
                                    tempDir.deleteRecursively()
                                }
                            }
                            statusMsg = "Safely extracted $count file(s) to Downloads/OmniTool-Output."
                        } catch (e: Exception) {
                            isError = true
                            statusMsg = "Extract failed: ${e.message}"
                        } finally {
                            busy = false
                        }
                    }
                },
                enabled = zipUri != null && !busy,
                modifier = Modifier.fillMaxWidth(),
            ) {
                if (busy) CircularProgressIndicator(strokeWidth = 2.dp) else Text("Extract ZIP Safely")
            }
        }

        statusMsg?.let { StatusBanner(it, isError = isError) }

        outputZip?.let { file ->
            SectionCard {
                Text("Archive Ready: ${file.name}", fontWeight = FontWeight.Bold)
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                ) {
                    Button(
                        onClick = {
                            scope.launch {
                                try {
                                    val loc = withContext(Dispatchers.IO) {
                                        FileUtils.saveToPublicStorage(context, file, file.name, "application/zip", isImage = false)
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
                        onClick = { FileUtils.shareFile(context, file, "application/zip") },
                        modifier = Modifier.weight(1f),
                    ) {
                        Text("Share")
                    }
                }
            }
        }
    }
}
