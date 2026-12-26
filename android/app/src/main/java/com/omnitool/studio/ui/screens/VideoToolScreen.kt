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
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import com.omnitool.studio.data.ProcessingQueue
import com.omnitool.studio.ui.components.MutedCaption
import com.omnitool.studio.ui.components.SectionCard
import com.omnitool.studio.ui.components.StatusBanner
import com.omnitool.studio.util.FileUtils
import com.omnitool.studio.util.MediaEngine
import com.omnitool.studio.util.MediaMeta
import com.omnitool.studio.util.VideoTransformerHelper
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import java.io.File

private enum class VideoMode(val label: String) {
    CUT("Cut / Trim"),
    COMPRESS("Compress / Resize"),
    MERGE("Merge MP4s"),
    ROTATE("Rotate"),
    GIF("Video → GIF"),
    FRAME("Frame & Sheet"),
    SUBTITLES("SRT ↔ VTT"),
    EXTRACT_AUDIO("Extract Audio"),
    INFO("Metadata"),
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
fun VideoToolScreen() {
    val context = LocalContext.current
    val scope = rememberCoroutineScope()

    var mode by remember { mutableStateOf(VideoMode.CUT) }
    var videoUri by remember { mutableStateOf<Uri?>(null) }
    var videoName by remember { mutableStateOf("") }
    var meta by remember { mutableStateOf<MediaMeta?>(null) }

    var startSec by remember { mutableFloatStateOf(0f) }
    var endSec by remember { mutableFloatStateOf(5f) }
    var gifWidth by remember { mutableIntStateOf(320) }
    var gifFps by remember { mutableIntStateOf(6) }
    var rotateDeg by remember { mutableIntStateOf(90) }
    var mergeUris by remember { mutableStateOf<List<Uri>>(emptyList()) }
    var subtitleUri by remember { mutableStateOf<Uri?>(null) }
    var subtitleName by remember { mutableStateOf("") }
    var targetHeight by remember { mutableStateOf<Int?>(720) }
    var useHevc by remember { mutableStateOf(false) }
    var watermarkText by remember { mutableStateOf("") }
    var removeAudio by remember { mutableStateOf(false) }

    var busy by remember { mutableStateOf(false) }
    var statusMsg by remember { mutableStateOf<String?>(null) }
    var isError by remember { mutableStateOf(false) }
    var outputFile by remember { mutableStateOf<File?>(null) }
    var outputMime by remember { mutableStateOf("video/mp4") }
    var outputIsImage by remember { mutableStateOf(false) }

    val mergePicker = rememberLauncherForActivityResult(ActivityResultContracts.OpenMultipleDocuments()) { uris ->
        if (uris.isNotEmpty()) {
            mergeUris = uris
            statusMsg = "Selected ${uris.size} video(s) to merge."
            isError = false
        }
    }

    val subPicker = rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()) { uri ->
        if (uri != null) {
            subtitleUri = uri
            subtitleName = FileUtils.getFileName(context, uri)
            statusMsg = null
            outputFile = null
        }
    }

    val picker = rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()) { uri ->
        if (uri != null) {
            videoUri = uri
            videoName = FileUtils.getFileName(context, uri)
            outputFile = null
            statusMsg = null
            scope.launch {
                val info = withContext(Dispatchers.IO) {
                    try { MediaEngine.inspectMedia(context, uri) } catch (_: Exception) { null }
                }
                meta = info
                if (info != null) {
                    startSec = 0f
                    endSec = (info.durationMs / 1000f).coerceAtLeast(1f)
                }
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
            VideoMode.entries.forEach { m ->
                FilterChip(selected = mode == m, onClick = { mode = m; statusMsg = null; outputFile = null }, label = { Text(m.label) })
            }
        }

        SectionCard {
            Text("Select Video", fontWeight = FontWeight.Bold)
            Button(onClick = { picker.launch(arrayOf("video/*")) }, modifier = Modifier.fillMaxWidth()) {
                Text(if (videoUri == null) "Pick Video File" else "Change: $videoName")
            }
            meta?.let { info ->
                MutedCaption("${info.width}×${info.height} • ${MediaEngine.formatDuration(info.durationMs)} • ${if (info.bitrateBps > 0) "${info.bitrateBps / 1000} kbps" else "—"}")
            }
        }

        when (mode) {
            VideoMode.COMPRESS -> {
                SectionCard {
                    Text("Hardware Transcode, Resize & Watermark (Media3)", fontWeight = FontWeight.Bold)
                    Text("Resolution")
                    FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                        listOf(null to "Original", 1080 to "1080p", 720 to "720p", 480 to "480p").forEach { (h, lbl) ->
                            FilterChip(selected = targetHeight == h, onClick = { targetHeight = h }, label = { Text(lbl) })
                        }
                    }
                    Text("Video Codec")
                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        FilterChip(selected = !useHevc, onClick = { useHevc = false }, label = { Text("H.264 (Best Compat)") })
                        FilterChip(selected = useHevc, onClick = { useHevc = true }, label = { Text("H.265 / HEVC") })
                    }
                    OutlinedTextField(
                        value = watermarkText,
                        onValueChange = { watermarkText = it },
                        label = { Text("Optional Watermark Text") },
                        modifier = Modifier.fillMaxWidth(),
                        singleLine = true,
                    )
                    Row {
                        Checkbox(checked = removeAudio, onCheckedChange = { removeAudio = it })
                        Text("Mute / remove audio track", modifier = Modifier.padding(top = 12.dp))
                    }
                }
                Button(
                    onClick = {
                        val uri = videoUri ?: return@Button
                        busy = true
                        isError = false
                        val origSize = FileUtils.getFileSize(context, uri)
                        val codecLbl = if (useHevc) "HEVC" else "H.264"
                        ProcessingQueue.enqueue(context, "Compress $videoName ($codecLbl)", "Video Compress", videoName, "video/mp4") { onProgress ->
                            onProgress(0.1f)
                            val dest = FileUtils.uniqueCacheFile(context, "${FileUtils.safeBaseName(videoName)}_${codecLbl.lowercase()}", "mp4")
                            VideoTransformerHelper.transcodeVideo(
                                context = context,
                                inputUri = uri,
                                outputFile = dest,
                                targetHeight = targetHeight,
                                useHevc = useHevc,
                                watermarkText = watermarkText,
                                removeAudio = removeAudio,
                            )
                            outputMime = "video/mp4"
                            outputIsImage = false
                            outputFile = dest
                            val msg = "Compressed ($codecLbl): ${FileUtils.formatBytes(origSize)} → ${FileUtils.formatBytes(dest.length())}"
                            statusMsg = msg
                            busy = false
                            msg to dest
                        }
                        statusMsg = "Transcoding with hardware Media3 Transformer…"
                    },
                    enabled = videoUri != null && !busy,
                    modifier = Modifier.fillMaxWidth(),
                ) {
                    if (busy) CircularProgressIndicator(strokeWidth = 2.dp) else Text("Compress & Export MP4")
                }
            }

            VideoMode.CUT -> {
                meta?.let { info ->
                    val maxSec = (info.durationMs / 1000f).coerceAtLeast(1f)
                    val estBytes = MediaEngine.estimateVideoBytes(info.bitrateBps, ((endSec - startSec) * 1000).toLong())
                    SectionCard {
                        Text("Lossless Stream-Copy Trim", fontWeight = FontWeight.Bold)
                        if (estBytes > 0L) MutedCaption("Estimated output: ~${FileUtils.formatBytes(estBytes)}")
                        Text("Start: ${"%.1f".format(startSec)}s")
                        Slider(value = startSec, onValueChange = { startSec = it.coerceAtMost(endSec - 0.5f).coerceAtLeast(0f) }, valueRange = 0f..maxSec)
                        Text("End: ${"%.1f".format(endSec)}s")
                        Slider(value = endSec, onValueChange = { endSec = it.coerceAtLeast(startSec + 0.5f).coerceAtMost(maxSec) }, valueRange = 0f..maxSec)
                    }
                }
                Button(
                    onClick = {
                        val uri = videoUri ?: return@Button
                        busy = true
                        isError = false
                        ProcessingQueue.enqueue(context, "Trim $videoName", "Video Cutter", videoName, "video/mp4") { onProgress ->
                            val dest = FileUtils.uniqueCacheFile(context, "${FileUtils.safeBaseName(videoName)}_cut", "mp4")
                            MediaEngine.trimMedia(context, uri, dest, (startSec * 1000).toLong(), (endSec * 1000).toLong(), includeVideo = true, includeAudio = true, onProgress = onProgress)
                            outputMime = "video/mp4"
                            outputIsImage = false
                            outputFile = dest
                            val msg = "Trimmed → ${dest.name} (${FileUtils.formatBytes(dest.length())})"
                            statusMsg = msg
                            busy = false
                            msg to dest
                        }
                        statusMsg = "Trimming in background queue…"
                    },
                    enabled = videoUri != null && !busy,
                    modifier = Modifier.fillMaxWidth(),
                ) {
                    if (busy) CircularProgressIndicator(strokeWidth = 2.dp) else Text("Cut & Export Video")
                }
            }

            VideoMode.MERGE -> {
                SectionCard {
                    Text("Merge Compatible MP4 Videos", fontWeight = FontWeight.Bold)
                    MutedCaption("Concatenates videos with matching codec/resolution losslessly.")
                    Button(onClick = { mergePicker.launch(arrayOf("video/mp4", "video/*")) }, modifier = Modifier.fillMaxWidth()) {
                        Text(if (mergeUris.isEmpty()) "Select MP4 Videos" else "Selected (${mergeUris.size})")
                    }
                }
                Button(
                    onClick = {
                        busy = true
                        isError = false
                        ProcessingQueue.enqueue(context, "Merge ${mergeUris.size} videos", "Video Merger", "${mergeUris.size} files", "video/mp4") { onProgress ->
                            val dest = FileUtils.uniqueCacheFile(context, "omnitool_merged", "mp4")
                            MediaEngine.mergeMp4Videos(context, mergeUris, dest, onProgress)
                            outputMime = "video/mp4"
                            outputIsImage = false
                            outputFile = dest
                            val msg = "Merged ${mergeUris.size} video(s) → ${dest.name} (${FileUtils.formatBytes(dest.length())})"
                            statusMsg = msg
                            busy = false
                            msg to dest
                        }
                        statusMsg = "Merging videos in background queue…"
                    },
                    enabled = mergeUris.size >= 2 && !busy,
                    modifier = Modifier.fillMaxWidth(),
                ) {
                    if (busy) CircularProgressIndicator(strokeWidth = 2.dp) else Text("Merge Videos")
                }
            }

            VideoMode.ROTATE -> {
                SectionCard {
                    Text("Lossless Rotate (Orientation Hint)", fontWeight = FontWeight.Bold)
                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        listOf(0, 90, 180, 270).forEach { deg ->
                            FilterChip(selected = rotateDeg == deg, onClick = { rotateDeg = deg }, label = { Text("${deg}°") })
                        }
                    }
                    MutedCaption("Updates MP4 orientation metadata without re-encoding.")
                }
                Button(
                    onClick = {
                        val uri = videoUri ?: return@Button
                        busy = true
                        isError = false
                        ProcessingQueue.enqueue(context, "Rotate $videoName (${rotateDeg}°)", "Video Rotate", videoName, "video/mp4") { onProgress ->
                            val dest = FileUtils.uniqueCacheFile(context, "${FileUtils.safeBaseName(videoName)}_rot$rotateDeg", "mp4")
                            MediaEngine.rotateVideoLossless(context, uri, dest, rotateDeg, onProgress)
                            outputMime = "video/mp4"
                            outputIsImage = false
                            outputFile = dest
                            val msg = "Rotated ${rotateDeg}° → ${dest.name} (${FileUtils.formatBytes(dest.length())})"
                            statusMsg = msg
                            busy = false
                            msg to dest
                        }
                        statusMsg = "Rotating in background queue…"
                    },
                    enabled = videoUri != null && !busy,
                    modifier = Modifier.fillMaxWidth(),
                ) {
                    if (busy) CircularProgressIndicator(strokeWidth = 2.dp) else Text("Rotate Video")
                }
            }

            VideoMode.SUBTITLES -> {
                SectionCard {
                    Text("Subtitle Converter (SRT ↔ VTT)", fontWeight = FontWeight.Bold)
                    Button(onClick = { subPicker.launch(arrayOf("*/*")) }, modifier = Modifier.fillMaxWidth()) {
                        Text(if (subtitleUri == null) "Pick .srt or .vtt File" else "Change: $subtitleName")
                    }
                }
                Row(modifier = Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    Button(
                        onClick = {
                            val uri = subtitleUri ?: return@Button
                            scope.launch {
                                try {
                                    val dest = withContext(Dispatchers.IO) {
                                        val txt = context.contentResolver.openInputStream(uri)?.bufferedReader()?.use { it.readText() } ?: error("Could not read file.")
                                        FileUtils.uniqueCacheFile(context, FileUtils.safeBaseName(subtitleName), "vtt").also { it.writeText(MediaEngine.srtToVtt(txt)) }
                                    }
                                    outputMime = "text/vtt"
                                    outputIsImage = false
                                    outputFile = dest
                                    isError = false
                                    statusMsg = "Converted → ${dest.name}"
                                } catch (e: Exception) {
                                    isError = true
                                    statusMsg = "Failed: ${e.message}"
                                }
                            }
                        },
                        enabled = subtitleUri != null,
                        modifier = Modifier.weight(1f),
                    ) { Text("To VTT") }
                    OutlinedButton(
                        onClick = {
                            val uri = subtitleUri ?: return@OutlinedButton
                            scope.launch {
                                try {
                                    val dest = withContext(Dispatchers.IO) {
                                        val txt = context.contentResolver.openInputStream(uri)?.bufferedReader()?.use { it.readText() } ?: error("Could not read file.")
                                        FileUtils.uniqueCacheFile(context, FileUtils.safeBaseName(subtitleName), "srt").also { it.writeText(MediaEngine.vttToSrt(txt)) }
                                    }
                                    outputMime = "application/x-subrip"
                                    outputIsImage = false
                                    outputFile = dest
                                    isError = false
                                    statusMsg = "Converted → ${dest.name}"
                                } catch (e: Exception) {
                                    isError = true
                                    statusMsg = "Failed: ${e.message}"
                                }
                            }
                        },
                        enabled = subtitleUri != null,
                        modifier = Modifier.weight(1f),
                    ) { Text("To SRT") }
                }
            }

            VideoMode.GIF -> {
                meta?.let { info ->
                    val maxSec = (info.durationMs / 1000f).coerceAtLeast(1f)
                    SectionCard {
                        Text("Video → Animated GIF", fontWeight = FontWeight.Bold)
                        Text("Start: ${"%.1f".format(startSec)}s")
                        Slider(value = startSec, onValueChange = { startSec = it.coerceAtMost(endSec - 0.5f).coerceAtLeast(0f) }, valueRange = 0f..maxSec)
                        Text("End: ${"%.1f".format(endSec)}s")
                        Slider(value = endSec, onValueChange = { endSec = it.coerceAtLeast(startSec + 0.5f).coerceAtMost(maxSec) }, valueRange = 0f..maxSec)
                        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                            listOf(240, 320, 480).forEach { w ->
                                FilterChip(selected = gifWidth == w, onClick = { gifWidth = w }, label = { Text("${w}px") })
                            }
                        }
                        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                            listOf(4, 6, 8, 10).forEach { f ->
                                FilterChip(selected = gifFps == f, onClick = { gifFps = f }, label = { Text("$f fps") })
                            }
                        }
                        MutedCaption("Encodes an animated GIF89a completely offline (max 90 frames).")
                    }
                }
                Button(
                    onClick = {
                        val uri = videoUri ?: return@Button
                        busy = true
                        isError = false
                        ProcessingQueue.enqueue(context, "GIF: $videoName", "Video to GIF", videoName, "image/gif") { onProgress ->
                            val dest = FileUtils.uniqueCacheFile(context, FileUtils.safeBaseName(videoName), "gif")
                            val frames = MediaEngine.videoToGif(context, uri, dest, (startSec * 1000).toLong(), (endSec * 1000).toLong(), gifWidth, gifFps, onProgress)
                            outputMime = "image/gif"
                            outputIsImage = true
                            outputFile = dest
                            val msg = "Created GIF ($frames frames, ${FileUtils.formatBytes(dest.length())})"
                            statusMsg = msg
                            busy = false
                            msg to dest
                        }
                        statusMsg = "Encoding GIF in background queue…"
                    },
                    enabled = videoUri != null && !busy,
                    modifier = Modifier.fillMaxWidth(),
                ) {
                    if (busy) CircularProgressIndicator(strokeWidth = 2.dp) else Text("Create Animated GIF")
                }
            }

            VideoMode.FRAME -> {
                meta?.let { info ->
                    val maxSec = (info.durationMs / 1000f).coerceAtLeast(1f)
                    SectionCard {
                        Text("Screenshot & Thumbnail Contact Sheet", fontWeight = FontWeight.Bold)
                        Text("Timestamp: ${"%.1f".format(startSec)}s")
                        Slider(value = startSec, onValueChange = { startSec = it }, valueRange = 0f..maxSec)
                    }
                }
                Row(modifier = Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    Button(
                        onClick = {
                            val uri = videoUri ?: return@Button
                            busy = true
                            isError = false
                            scope.launch {
                                try {
                                    val (dest, dims) = withContext(Dispatchers.IO) {
                                        val f = FileUtils.uniqueCacheFile(context, "${FileUtils.safeBaseName(videoName)}_frame", "png")
                                        f to MediaEngine.captureFrame(context, uri, (startSec * 1000).toLong(), f, isPng = true)
                                    }
                                    outputMime = "image/png"
                                    outputIsImage = true
                                    outputFile = dest
                                    statusMsg = "Captured ${dims.first}×${dims.second} frame → ${dest.name}"
                                } catch (e: Exception) {
                                    isError = true
                                    statusMsg = "Failed: ${e.message}"
                                } finally {
                                    busy = false
                                }
                            }
                        },
                        enabled = videoUri != null && !busy,
                        modifier = Modifier.weight(1f),
                    ) { Text("Capture Frame") }
                    OutlinedButton(
                        onClick = {
                            val uri = videoUri ?: return@OutlinedButton
                            busy = true
                            isError = false
                            scope.launch {
                                try {
                                    val dest = withContext(Dispatchers.IO) {
                                        val f = FileUtils.uniqueCacheFile(context, "${FileUtils.safeBaseName(videoName)}_sheet", "jpg")
                                        MediaEngine.generateThumbnailSheet(context, uri, f, 3, 3)
                                        f
                                    }
                                    outputMime = "image/jpeg"
                                    outputIsImage = true
                                    outputFile = dest
                                    statusMsg = "Generated 3×3 thumbnail sheet → ${dest.name}"
                                } catch (e: Exception) {
                                    isError = true
                                    statusMsg = "Failed: ${e.message}"
                                } finally {
                                    busy = false
                                }
                            }
                        },
                        enabled = videoUri != null && !busy,
                        modifier = Modifier.weight(1f),
                    ) { Text("3×3 Sheet") }
                }
            }

            VideoMode.EXTRACT_AUDIO -> {
                Button(
                    onClick = {
                        val uri = videoUri ?: return@Button
                        busy = true
                        isError = false
                        scope.launch {
                            try {
                                val out = withContext(Dispatchers.IO) {
                                    val dest = FileUtils.uniqueCacheFile(context, "${FileUtils.safeBaseName(videoName)}_audio", "m4a")
                                    MediaEngine.extractAudio(context, uri, dest)
                                    dest
                                }
                                outputMime = "audio/mp4"
                                outputIsImage = false
                                outputFile = out
                                statusMsg = "Extracted audio → ${out.name} (${FileUtils.formatBytes(out.length())})"
                            } catch (e: Exception) {
                                isError = true
                                statusMsg = "Failed: ${e.message}"
                            } finally {
                                busy = false
                            }
                        }
                    },
                    enabled = videoUri != null && !busy,
                    modifier = Modifier.fillMaxWidth(),
                ) { Text("Extract Audio Track (.m4a)") }
            }

            VideoMode.INFO -> {
                meta?.let { info ->
                    SectionCard {
                        Text("Video Details", fontWeight = FontWeight.Bold)
                        MutedCaption("Resolution: ${info.width}×${info.height}")
                        MutedCaption("Duration: ${MediaEngine.formatDuration(info.durationMs)}")
                        MutedCaption("MIME: ${info.mimeType.ifBlank { "—" }}")
                        MutedCaption("Bitrate: ${if (info.bitrateBps > 0) "${info.bitrateBps / 1000} kbps" else "—"}")
                        MutedCaption("Has Video: ${if (info.hasVideo) "Yes" else "No"} • Has Audio: ${if (info.hasAudio) "Yes" else "No"}")
                    }
                }
            }
        }

        statusMsg?.let { StatusBanner(it, isError = isError) }

        outputFile?.let { file ->
            SectionCard {
                Text("Output Ready: ${file.name}", fontWeight = FontWeight.Bold)
                Row(modifier = Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    Button(
                        onClick = {
                            scope.launch {
                                try {
                                    val loc = withContext(Dispatchers.IO) {
                                        FileUtils.saveToPublicStorage(context, file, file.name, outputMime, isImage = outputIsImage)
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
                    ) { Text(if (outputIsImage) "Save to Gallery" else "Save to Downloads") }
                    OutlinedButton(
                        onClick = { FileUtils.shareFile(context, file, outputMime) },
                        modifier = Modifier.weight(1f),
                    ) { Text("Share") }
                }
            }
        }
    }
}
