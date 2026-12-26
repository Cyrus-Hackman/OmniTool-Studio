package com.omnitool.studio.ui.screens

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
import org.apache.commons.compress.archivers.sevenz.SevenZOutputFile
import org.apache.commons.compress.archivers.tar.TarArchiveEntry
import org.apache.commons.compress.archivers.tar.TarArchiveInputStream
import org.apache.commons.compress.archivers.tar.TarArchiveOutputStream
import org.apache.commons.compress.compressors.bzip2.BZip2CompressorOutputStream
import org.apache.commons.compress.compressors.xz.XZCompressorOutputStream
import java.io.File
import java.io.FileOutputStream
import java.util.zip.Deflater
import java.util.zip.GZIPInputStream
import java.util.zip.GZIPOutputStream
import java.util.zip.ZipEntry
import java.util.zip.ZipInputStream
import java.util.zip.ZipOutputStream

private enum class ArchiveMode(val label: String) {
    CREATE_ZIP("Create ZIP"),
    CREATE_TAR_GZ("TAR.GZ"),
    CREATE_TAR_BZ2("TAR.BZ2"),
    CREATE_TAR_XZ("TAR.XZ"),
    CREATE_7Z("Create 7z"),
    BROWSE("Browse Archive"),
    EXTRACT("Extract Safely"),
    REPACK("Repack ZIP ↔ TAR.GZ"),
}

private fun writeTarHeader(out: java.io.OutputStream, name: String, size: Long) {
    val header = ByteArray(512)
    val safeName = name.take(99).toByteArray(Charsets.UTF_8)
    safeName.copyInto(header, 0)
    "0000644\u0000".toByteArray(Charsets.US_ASCII).copyInto(header, 100)
    "0000000\u0000".toByteArray(Charsets.US_ASCII).copyInto(header, 108)
    "0000000\u0000".toByteArray(Charsets.US_ASCII).copyInto(header, 116)
    val sizeOct = "%011o\u0000".format(size).toByteArray(Charsets.US_ASCII)
    sizeOct.copyInto(header, 124)
    val mtimeOct = "%011o\u0000".format(System.currentTimeMillis() / 1000L).toByteArray(Charsets.US_ASCII)
    mtimeOct.copyInto(header, 136)
    for (i in 148 until 156) header[i] = ' '.code.toByte()
    header[156] = '0'.code.toByte()
    "ustar\u0000".toByteArray(Charsets.US_ASCII).copyInto(header, 257)
    "00".toByteArray(Charsets.US_ASCII).copyInto(header, 263)
    var sum = 0
    for (b in header) sum += b.toInt() and 0xFF
    val chk = "%06o\u0000 ".format(sum).toByteArray(Charsets.US_ASCII)
    chk.copyInto(header, 148)
    out.write(header)
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
fun ArchiveToolScreen() {
    val context = LocalContext.current
    val scope = rememberCoroutineScope()

    var mode by remember { mutableStateOf(ArchiveMode.CREATE_ZIP) }
    var fileUris by remember { mutableStateOf<List<Uri>>(emptyList()) }
    var archiveUri by remember { mutableStateOf<Uri?>(null) }
    var archiveName by remember { mutableStateOf("") }
    var level by remember { mutableIntStateOf(Deflater.DEFAULT_COMPRESSION) }
    var entriesList by remember { mutableStateOf<List<String>>(emptyList()) }

    var busy by remember { mutableStateOf(false) }
    var statusMsg by remember { mutableStateOf<String?>(null) }
    var isError by remember { mutableStateOf(false) }
    var outputArchive by remember { mutableStateOf<File?>(null) }
    var outputMime by remember { mutableStateOf("application/zip") }

    val multiPicker = rememberLauncherForActivityResult(ActivityResultContracts.OpenMultipleDocuments()) { uris ->
        if (uris.isNotEmpty()) {
            fileUris = uris
            outputArchive = null
            statusMsg = null
        }
    }

    val arcPicker = rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()) { uri ->
        if (uri != null) {
            archiveUri = uri
            archiveName = FileUtils.getFileName(context, uri)
            entriesList = emptyList()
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
        FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
            ArchiveMode.entries.forEach { m ->
                FilterChip(
                    selected = mode == m,
                    onClick = {
                        mode = m
                        statusMsg = null
                        outputArchive = null
                    },
                    label = { Text(m.label) },
                )
            }
        }

        when (mode) {
            ArchiveMode.CREATE_ZIP, ArchiveMode.CREATE_TAR_GZ -> {
                val isTarGz = mode == ArchiveMode.CREATE_TAR_GZ
                SectionCard {
                    Text(if (isTarGz) "Create TAR.GZ Archive" else "Create ZIP Archive", fontWeight = FontWeight.Bold)
                    Button(onClick = { multiPicker.launch(arrayOf("*/*")) }, modifier = Modifier.fillMaxWidth()) {
                        Text(if (fileUris.isEmpty()) "Select Files" else "Change Files (${fileUris.size})")
                    }
                    if (!isTarGz) {
                        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                            listOf(Deflater.BEST_SPEED to "Fast", Deflater.DEFAULT_COMPRESSION to "Balanced", Deflater.BEST_COMPRESSION to "Max").forEach { (lvl, lbl) ->
                                FilterChip(selected = level == lvl, onClick = { level = lvl }, label = { Text(lbl) })
                            }
                        }
                    }
                }
                Button(
                    onClick = {
                        busy = true
                        isError = false
                        scope.launch {
                            try {
                                val (outFile, totalIn) = withContext(Dispatchers.IO) {
                                    var origBytes = 0L
                                    if (isTarGz) {
                                        val dest = FileUtils.uniqueCacheFile(context, "omnitool_archive", "tar.gz")
                                        GZIPOutputStream(FileOutputStream(dest)).use { gzos ->
                                            fileUris.forEach { uri ->
                                                val name = FileUtils.getFileName(context, uri)
                                                val tmp = File.createTempFile("tar_in_", "", context.cacheDir)
                                                try {
                                                    context.contentResolver.openInputStream(uri)?.use { inp ->
                                                        FileOutputStream(tmp).use { o -> origBytes += inp.copyTo(o) }
                                                    }
                                                    writeTarHeader(gzos, name, tmp.length())
                                                    tmp.inputStream().use { it.copyTo(gzos) }
                                                    val pad = ((512 - (tmp.length() % 512)) % 512).toInt()
                                                    if (pad > 0) gzos.write(ByteArray(pad))
                                                } finally {
                                                    tmp.delete()
                                                }
                                            }
                                            gzos.write(ByteArray(1024)) // TAR EOF blocks
                                        }
                                        dest to origBytes
                                    } else {
                                        val dest = FileUtils.uniqueCacheFile(context, "omnitool_archive", "zip")
                                        val used = mutableSetOf<String>()
                                        ZipOutputStream(FileOutputStream(dest)).use { zos ->
                                            zos.setLevel(level)
                                            fileUris.forEach { uri ->
                                                var name = FileUtils.getFileName(context, uri)
                                                if (!used.add(name)) {
                                                    val stem = name.substringBeforeLast('.', name)
                                                    val ext = name.substringAfterLast('.', "")
                                                    var idx = 1
                                                    while (!used.add(if (ext.isNotEmpty()) "${stem}_$idx.$ext" else "${stem}_$idx")) idx++
                                                    name = if (ext.isNotEmpty()) "${stem}_$idx.$ext" else "${stem}_$idx"
                                                }
                                                zos.putNextEntry(ZipEntry(name))
                                                context.contentResolver.openInputStream(uri)?.use { inp -> origBytes += inp.copyTo(zos) }
                                                zos.closeEntry()
                                            }
                                        }
                                        dest to origBytes
                                    }
                                }
                                outputMime = if (isTarGz) "application/gzip" else "application/zip"
                                outputArchive = outFile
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
                    if (busy) CircularProgressIndicator(strokeWidth = 2.dp) else Text(if (isTarGz) "Create TAR.GZ" else "Create ZIP")
                }
            }

            ArchiveMode.CREATE_TAR_BZ2, ArchiveMode.CREATE_TAR_XZ, ArchiveMode.CREATE_7Z -> {
                val ext = when (mode) {
                    ArchiveMode.CREATE_TAR_BZ2 -> "tar.bz2"
                    ArchiveMode.CREATE_TAR_XZ -> "tar.xz"
                    else -> "7z"
                }
                val title = "Create ${ext.uppercase()}"
                SectionCard {
                    Text(title, fontWeight = FontWeight.Bold)
                    Button(onClick = { multiPicker.launch(arrayOf("*/*")) }, modifier = Modifier.fillMaxWidth()) {
                        Text(if (fileUris.isEmpty()) "Select Files" else "Change Files (${fileUris.size})")
                    }
                }
                Button(
                    onClick = {
                        busy = true
                        isError = false
                        scope.launch {
                            try {
                                val (outFile, totalIn) = withContext(Dispatchers.IO) {
                                    var origBytes = 0L
                                    val dest = FileUtils.uniqueCacheFile(context, "omnitool_archive", ext)
                                    when (mode) {
                                        ArchiveMode.CREATE_7Z -> {
                                            SevenZOutputFile(dest).use { sevenZ ->
                                                fileUris.forEach { uri ->
                                                    val nm = FileUtils.getFileName(context, uri)
                                                    val tmp = File.createTempFile("7z_in_", "", context.cacheDir)
                                                    try {
                                                        context.contentResolver.openInputStream(uri)?.use { inp ->
                                                            FileOutputStream(tmp).use { o -> origBytes += inp.copyTo(o) }
                                                        }
                                                        val entry = sevenZ.createArchiveEntry(tmp, nm)
                                                        sevenZ.putArchiveEntry(entry)
                                                        tmp.inputStream().use { inp ->
                                                            val buf = ByteArray(16 * 1024)
                                                            while (true) {
                                                                val r = inp.read(buf)
                                                                if (r <= 0) break
                                                                sevenZ.write(buf, 0, r)
                                                            }
                                                        }
                                                        sevenZ.closeArchiveEntry()
                                                    } finally {
                                                        tmp.delete()
                                                    }
                                                }
                                            }
                                        }
                                        else -> {
                                            val rawOut = FileOutputStream(dest)
                                            val compOut = if (mode == ArchiveMode.CREATE_TAR_BZ2) {
                                                BZip2CompressorOutputStream(rawOut)
                                            } else {
                                                XZCompressorOutputStream(rawOut)
                                            }
                                            TarArchiveOutputStream(compOut).use { tos ->
                                                tos.setLongFileMode(TarArchiveOutputStream.LONGFILE_POSIX)
                                                fileUris.forEach { uri ->
                                                    val nm = FileUtils.getFileName(context, uri)
                                                    val tmp = File.createTempFile("tarx_", "", context.cacheDir)
                                                    try {
                                                        context.contentResolver.openInputStream(uri)?.use { inp ->
                                                            FileOutputStream(tmp).use { o -> origBytes += inp.copyTo(o) }
                                                        }
                                                        val entry = TarArchiveEntry(tmp, nm)
                                                        tos.putArchiveEntry(entry)
                                                        tmp.inputStream().use { it.copyTo(tos) }
                                                        tos.closeArchiveEntry()
                                                    } finally {
                                                        tmp.delete()
                                                    }
                                                }
                                            }
                                        }
                                    }
                                    dest to origBytes
                                }
                                outputMime = "application/octet-stream"
                                outputArchive = outFile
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
                    if (busy) CircularProgressIndicator(strokeWidth = 2.dp) else Text(title)
                }
            }

            ArchiveMode.REPACK -> {
                SectionCard {
                    Text("Repack ZIP ↔ TAR.GZ", fontWeight = FontWeight.Bold)
                    MutedCaption("Pick a .zip or .tar.gz archive to convert between formats.")
                    Button(onClick = { arcPicker.launch(arrayOf("*/*")) }, modifier = Modifier.fillMaxWidth()) {
                        Text(if (archiveUri == null) "Pick ZIP or TAR.GZ Archive" else "Change: $archiveName")
                    }
                }
                Row(modifier = Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    Button(
                        onClick = {
                            val uri = archiveUri ?: return@Button
                            busy = true
                            isError = false
                            scope.launch {
                                try {
                                    val (outFile, entryCount) = withContext(Dispatchers.IO) {
                                        val dest = FileUtils.uniqueCacheFile(context, "${FileUtils.safeBaseName(archiveName)}_repacked", "tar.gz")
                                        var count = 0
                                        GZIPOutputStream(FileOutputStream(dest)).use { gzos ->
                                            context.contentResolver.openInputStream(uri)?.use { inp ->
                                                ZipInputStream(inp).use { zis ->
                                                    while (true) {
                                                        val entry = zis.nextEntry ?: break
                                                        if (!entry.isDirectory) {
                                                            val tmp = File.createTempFile("rpk_", "", context.cacheDir)
                                                            try {
                                                                FileOutputStream(tmp).use { zis.copyTo(it) }
                                                                val safeEntryName = entry.name.replace("..", "_").trimStart('/')
                                                                writeTarHeader(gzos, safeEntryName, tmp.length())
                                                                tmp.inputStream().use { it.copyTo(gzos) }
                                                                val pad = ((512 - (tmp.length() % 512)) % 512).toInt()
                                                                if (pad > 0) gzos.write(ByteArray(pad))
                                                                count++
                                                            } finally {
                                                                tmp.delete()
                                                            }
                                                        }
                                                        zis.closeEntry()
                                                    }
                                                }
                                            }
                                            gzos.write(ByteArray(1024))
                                        }
                                        dest to count
                                    }
                                    outputMime = "application/gzip"
                                    outputArchive = outFile
                                    statusMsg = "Repacked $entryCount entry/entries → ${outFile.name} (${FileUtils.formatBytes(outFile.length())})"
                                } catch (e: Exception) {
                                    isError = true
                                    statusMsg = "Repack failed: ${e.message}"
                                } finally {
                                    busy = false
                                }
                            }
                        },
                        enabled = archiveUri != null && !busy,
                        modifier = Modifier.weight(1f),
                    ) { Text("ZIP → TAR.GZ") }
                    OutlinedButton(
                        onClick = {
                            val uri = archiveUri ?: return@OutlinedButton
                            busy = true
                            isError = false
                            scope.launch {
                                try {
                                    val (outFile, entryCount) = withContext(Dispatchers.IO) {
                                        val dest = FileUtils.uniqueCacheFile(context, "${FileUtils.safeBaseName(archiveName)}_repacked", "zip")
                                        var count = 0
                                        ZipOutputStream(FileOutputStream(dest)).use { zos ->
                                            context.contentResolver.openInputStream(uri)?.use { inp ->
                                                TarArchiveInputStream(GZIPInputStream(inp)).use { tis ->
                                                    while (true) {
                                                        val entry = tis.nextEntry ?: break
                                                        if (!entry.isDirectory) {
                                                            val safeName = entry.name.replace("..", "_").trimStart('/')
                                                            zos.putNextEntry(ZipEntry(safeName))
                                                            tis.copyTo(zos)
                                                            zos.closeEntry()
                                                            count++
                                                        }
                                                    }
                                                }
                                            }
                                        }
                                        dest to count
                                    }
                                    outputMime = "application/zip"
                                    outputArchive = outFile
                                    statusMsg = "Repacked $entryCount entry/entries → ${outFile.name} (${FileUtils.formatBytes(outFile.length())})"
                                } catch (e: Exception) {
                                    isError = true
                                    statusMsg = "Repack failed: ${e.message}"
                                } finally {
                                    busy = false
                                }
                            }
                        },
                        enabled = archiveUri != null && !busy,
                        modifier = Modifier.weight(1f),
                    ) { Text("TAR.GZ → ZIP") }
                }
            }

            ArchiveMode.BROWSE -> {
                SectionCard {
                    Text("Inspect ZIP Contents", fontWeight = FontWeight.Bold)
                    Button(onClick = { arcPicker.launch(arrayOf("application/zip", "*/*")) }, modifier = Modifier.fillMaxWidth()) {
                        Text(if (archiveUri == null) "Pick ZIP Archive" else "Change: $archiveName")
                    }
                }
                Button(
                    onClick = {
                        val uri = archiveUri ?: return@Button
                        busy = true
                        isError = false
                        scope.launch {
                            try {
                                entriesList = withContext(Dispatchers.IO) {
                                    val items = mutableListOf<String>()
                                    context.contentResolver.openInputStream(uri)?.use { inp ->
                                        ZipInputStream(inp).use { zis ->
                                            var e = zis.nextEntry
                                            while (e != null) {
                                                val prefix = if (e.isDirectory) "📁 " else "📄 "
                                                val sz = if (e.size >= 0) " (${FileUtils.formatBytes(e.size)})" else ""
                                                items.add("$prefix${e.name}$sz")
                                                zis.closeEntry()
                                                e = zis.nextEntry
                                            }
                                        }
                                    } ?: error("Could not read archive.")
                                    items
                                }
                                statusMsg = "Found ${entriesList.size} entry/entries."
                            } catch (e: Exception) {
                                isError = true
                                statusMsg = "Failed: ${e.message}"
                            } finally {
                                busy = false
                            }
                        }
                    },
                    enabled = archiveUri != null && !busy,
                    modifier = Modifier.fillMaxWidth(),
                ) { Text("List Contents") }
                if (entriesList.isNotEmpty()) {
                    SectionCard {
                        entriesList.take(100).forEach { MutedCaption(it) }
                    }
                }
            }

            ArchiveMode.EXTRACT -> {
                SectionCard {
                    Text("Extract ZIP or GZIP Safely", fontWeight = FontWeight.Bold)
                    Button(onClick = { arcPicker.launch(arrayOf("*/*")) }, modifier = Modifier.fillMaxWidth()) {
                        Text(if (archiveUri == null) "Pick Archive (.zip / .gz)" else "Change: $archiveName")
                    }
                    MutedCaption("Zip-Slip path validation blocks malicious '../' entries.")
                }
                Button(
                    onClick = {
                        val uri = archiveUri ?: return@Button
                        busy = true
                        isError = false
                        scope.launch {
                            try {
                                val count = withContext(Dispatchers.IO) {
                                    val tempDir = File(context.cacheDir, "arc_ext_${System.currentTimeMillis()}")
                                    tempDir.mkdirs()
                                    val canonicalRoot = tempDir.canonicalPath + File.separator
                                    var extracted = 0
                                    try {
                                        if (archiveName.lowercase().endsWith(".gz") && !archiveName.lowercase().endsWith(".tar.gz")) {
                                            val outName = archiveName.removeSuffix(".gz").ifBlank { "extracted_file" }
                                            val outF = File(tempDir, outName)
                                            context.contentResolver.openInputStream(uri)?.use { inp ->
                                                GZIPInputStream(inp).use { gz ->
                                                    FileOutputStream(outF).use { o -> gz.copyTo(o) }
                                                }
                                            }
                                            FileUtils.saveToPublicStorage(context, outF, outF.name, "application/octet-stream", isImage = false)
                                            extracted = 1
                                        } else {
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
                                                            FileOutputStream(candidate).use { o -> zis.copyTo(o) }
                                                            FileUtils.saveToPublicStorage(context, candidate, candidate.name, "application/octet-stream", isImage = false)
                                                            extracted++
                                                        }
                                                        zis.closeEntry()
                                                        entry = zis.nextEntry
                                                    }
                                                }
                                            } ?: error("Could not read archive.")
                                        }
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
                    enabled = archiveUri != null && !busy,
                    modifier = Modifier.fillMaxWidth(),
                ) {
                    if (busy) CircularProgressIndicator(strokeWidth = 2.dp) else Text("Extract Safely")
                }
            }
        }

        statusMsg?.let { StatusBanner(it, isError = isError) }

        outputArchive?.let { file ->
            SectionCard {
                Text("Archive Ready: ${file.name}", fontWeight = FontWeight.Bold)
                Row(modifier = Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    Button(
                        onClick = {
                            scope.launch {
                                try {
                                    val loc = withContext(Dispatchers.IO) {
                                        FileUtils.saveToPublicStorage(context, file, file.name, outputMime, isImage = false)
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
                        onClick = { FileUtils.shareFile(context, file, outputMime) },
                        modifier = Modifier.weight(1f),
                    ) { Text("Share") }
                }
            }
        }
    }
}
