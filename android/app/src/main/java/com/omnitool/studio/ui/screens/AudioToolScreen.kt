package com.omnitool.studio.ui.screens

import android.Manifest
import android.content.Context
import android.content.pm.PackageManager
import android.media.AudioDeviceInfo
import android.media.AudioManager
import android.media.MediaRecorder
import android.net.Uri
import android.os.Build
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.FilterChip
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Slider
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.core.content.ContextCompat
import com.omnitool.studio.ui.components.MutedCaption
import com.omnitool.studio.ui.components.SectionCard
import com.omnitool.studio.ui.components.StatusBanner
import com.omnitool.studio.util.FileUtils
import com.omnitool.studio.util.MediaEngine
import com.omnitool.studio.util.MediaMeta
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import java.io.File

private enum class AudioMode(val label: String) {
    CUT("Cut / Trim"),
    REMOVE_MIDDLE("Remove Middle"),
    MERGE("Merge WAVs"),
    EXTRACT("Extract from Video"),
    WAV_DSP("WAV Tools"),
    RECORDER("Recorder"),
    INFO("Metadata"),
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
fun AudioToolScreen() {
    val context = LocalContext.current
    val scope = rememberCoroutineScope()

    var mode by remember { mutableStateOf(AudioMode.CUT) }
    var mediaUri by remember { mutableStateOf<Uri?>(null) }
    var mediaName by remember { mutableStateOf("") }
    var meta by remember { mutableStateOf<MediaMeta?>(null) }

    var startSec by remember { mutableFloatStateOf(0f) }
    var endSec by remember { mutableFloatStateOf(10f) }
    var wavOp by remember { mutableStateOf("normalize") }
    var speedFactor by remember { mutableFloatStateOf(1.25f) }

    var isRecording by remember { mutableStateOf(false) }
    var recorder by remember { mutableStateOf<MediaRecorder?>(null) }
    var recordFile by remember { mutableStateOf<File?>(null) }
    var micLevel by remember { mutableFloatStateOf(0f) }
    val inputDevices = remember {
        val am = context.getSystemService(Context.AUDIO_SERVICE) as AudioManager
        am.getDevices(AudioManager.GET_DEVICES_INPUTS).toList()
    }
    var selectedMic by remember { mutableStateOf<AudioDeviceInfo?>(inputDevices.firstOrNull()) }

    var waveformPeaks by remember { mutableStateOf<FloatArray>(FloatArray(0)) }
    var mergeUris by remember { mutableStateOf<List<Uri>>(emptyList()) }

    LaunchedEffect(isRecording) {
        while (isRecording) {
            val amp = runCatching { recorder?.maxAmplitude ?: 0 }.getOrDefault(0)
            micLevel = (amp / 32767f).coerceIn(0f, 1f)
            delay(120)
        }
        micLevel = 0f
    }

    var busy by remember { mutableStateOf(false) }
    var statusMsg by remember { mutableStateOf<String?>(null) }
    var isError by remember { mutableStateOf(false) }
    var outputFile by remember { mutableStateOf<File?>(null) }
    var outputMime by remember { mutableStateOf("audio/mp4") }

    DisposableEffect(Unit) {
        onDispose {
            try { recorder?.stop() } catch (_: Exception) {}
            try { recorder?.release() } catch (_: Exception) {}
        }
    }

    val permLauncher = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) { granted ->
        if (!granted) {
            isError = true
            statusMsg = "Microphone permission is required for recording."
        }
    }

    val mergePicker = rememberLauncherForActivityResult(ActivityResultContracts.OpenMultipleDocuments()) { uris ->
        if (uris.isNotEmpty()) {
            mergeUris = uris
            statusMsg = "Selected ${uris.size} WAV file(s) to merge."
            isError = false
        }
    }

    val picker = rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()) { uri ->
        if (uri != null) {
            mediaUri = uri
            mediaName = FileUtils.getFileName(context, uri)
            outputFile = null
            statusMsg = null
            waveformPeaks = FloatArray(0)
            scope.launch {
                val (info, peaks) = withContext(Dispatchers.IO) {
                    val m = try { MediaEngine.inspectMedia(context, uri) } catch (_: Exception) { null }
                    val p = if (mediaName.lowercase().endsWith(".wav")) {
                        try {
                            val bytes = context.contentResolver.openInputStream(uri)?.use { it.readBytes() }
                            if (bytes != null) MediaEngine.computeWavWaveform(bytes, 56) else FloatArray(0)
                        } catch (_: Exception) {
                            FloatArray(0)
                        }
                    } else FloatArray(0)
                    m to p
                }
                meta = info
                waveformPeaks = peaks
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
            AudioMode.entries.forEach { m ->
                FilterChip(selected = mode == m, onClick = { mode = m; statusMsg = null; outputFile = null }, label = { Text(m.label) })
            }
        }

        when (mode) {
            AudioMode.CUT -> {
                SectionCard {
                    Text("Lossless Audio Cutter / Trimmer", fontWeight = FontWeight.Bold)
                    Button(onClick = { picker.launch(arrayOf("audio/*")) }, modifier = Modifier.fillMaxWidth()) {
                        Text(if (mediaUri == null) "Pick Audio File" else "Change: $mediaName")
                    }
                    meta?.let { info ->
                        val maxSec = (info.durationMs / 1000f).coerceAtLeast(1f)
                        MutedCaption("Duration: ${MediaEngine.formatDuration(info.durationMs)} • ${info.mimeType}")
                        Text("Start: ${"%.1f".format(startSec)}s")
                        Slider(value = startSec, onValueChange = { startSec = it.coerceAtMost(endSec - 0.5f).coerceAtLeast(0f) }, valueRange = 0f..maxSec)
                        Text("End: ${"%.1f".format(endSec)}s")
                        Slider(value = endSec, onValueChange = { endSec = it.coerceAtLeast(startSec + 0.5f).coerceAtMost(maxSec) }, valueRange = 0f..maxSec)
                    }
                }
                Button(
                    onClick = {
                        val uri = mediaUri ?: return@Button
                        busy = true
                        isError = false
                        scope.launch {
                            try {
                                val out = withContext(Dispatchers.IO) {
                                    val dest = FileUtils.uniqueCacheFile(context, "${FileUtils.safeBaseName(mediaName)}_cut", "m4a")
                                    MediaEngine.trimMedia(context, uri, dest, (startSec * 1000).toLong(), (endSec * 1000).toLong(), includeVideo = false, includeAudio = true)
                                    dest
                                }
                                outputMime = "audio/mp4"
                                outputFile = out
                                statusMsg = "Trimmed → ${out.name} (${FileUtils.formatBytes(out.length())})"
                            } catch (e: Exception) {
                                isError = true
                                statusMsg = "Failed: ${e.message}"
                            } finally {
                                busy = false
                            }
                        }
                    },
                    enabled = mediaUri != null && !busy,
                    modifier = Modifier.fillMaxWidth(),
                ) {
                    if (busy) CircularProgressIndicator(strokeWidth = 2.dp) else Text("Cut & Export (.m4a)")
                }
            }

            AudioMode.REMOVE_MIDDLE -> {
                SectionCard {
                    Text("Remove Middle Section (16-bit PCM WAV)", fontWeight = FontWeight.Bold)
                    Button(onClick = { picker.launch(arrayOf("audio/wav", "audio/x-wav", "*/*")) }, modifier = Modifier.fillMaxWidth()) {
                        Text(if (mediaUri == null) "Pick WAV File" else "Change: $mediaName")
                    }
                    if (waveformPeaks.isNotEmpty()) {
                        val barColor = MaterialTheme.colorScheme.primary
                        Canvas(modifier = Modifier.fillMaxWidth().height(56.dp)) {
                            val wStep = size.width / waveformPeaks.size
                            val midY = size.height / 2f
                            waveformPeaks.forEachIndexed { idx, peak ->
                                val x = idx * wStep + wStep / 2f
                                val half = peak * midY * 0.9f
                                drawLine(barColor, Offset(x, midY - half), Offset(x, midY + half), strokeWidth = (wStep * 0.6f).coerceAtLeast(2f))
                            }
                        }
                    }
                    meta?.let { info ->
                        val maxSec = (info.durationMs / 1000f).coerceAtLeast(1f)
                        MutedCaption("Cuts out [Start..End] and joins the remaining parts.")
                        Text("Cut Start: ${"%.1f".format(startSec)}s")
                        Slider(value = startSec, onValueChange = { startSec = it.coerceAtMost(endSec - 0.2f).coerceAtLeast(0f) }, valueRange = 0f..maxSec)
                        Text("Cut End: ${"%.1f".format(endSec)}s")
                        Slider(value = endSec, onValueChange = { endSec = it.coerceAtLeast(startSec + 0.2f).coerceAtMost(maxSec) }, valueRange = 0f..maxSec)
                    }
                }
                Button(
                    onClick = {
                        val uri = mediaUri ?: return@Button
                        busy = true
                        isError = false
                        scope.launch {
                            try {
                                val out = withContext(Dispatchers.IO) {
                                    val bytes = context.contentResolver.openInputStream(uri)?.use { it.readBytes() } ?: error("Could not read WAV.")
                                    val res = MediaEngine.removeMiddleWav(bytes, startSec, endSec)
                                    val dest = FileUtils.uniqueCacheFile(context, "${FileUtils.safeBaseName(mediaName)}_cutmid", "wav")
                                    dest.writeBytes(res)
                                    dest
                                }
                                outputMime = "audio/wav"
                                outputFile = out
                                statusMsg = "Removed middle → ${out.name} (${FileUtils.formatBytes(out.length())})"
                            } catch (e: Exception) {
                                isError = true
                                statusMsg = "Failed: ${e.message}"
                            } finally {
                                busy = false
                            }
                        }
                    },
                    enabled = mediaUri != null && !busy,
                    modifier = Modifier.fillMaxWidth(),
                ) {
                    if (busy) CircularProgressIndicator(strokeWidth = 2.dp) else Text("Remove Middle & Export (.wav)")
                }
            }

            AudioMode.MERGE -> {
                SectionCard {
                    Text("Merge Audio Files (Matching 16-bit PCM WAV)", fontWeight = FontWeight.Bold)
                    MutedCaption("Pick 2 or more WAV files with the same sample rate and channels.")
                    Button(onClick = { mergePicker.launch(arrayOf("audio/wav", "audio/x-wav", "*/*")) }, modifier = Modifier.fillMaxWidth()) {
                        Text(if (mergeUris.isEmpty()) "Select WAV Files" else "Selected (${mergeUris.size})")
                    }
                }
                Button(
                    onClick = {
                        busy = true
                        isError = false
                        scope.launch {
                            try {
                                val out = withContext(Dispatchers.IO) {
                                    val allBytes = mergeUris.map { uri ->
                                        context.contentResolver.openInputStream(uri)?.use { it.readBytes() } ?: error("Could not read WAV.")
                                    }
                                    val merged = MediaEngine.mergeWavs(allBytes)
                                    val dest = FileUtils.uniqueCacheFile(context, "omnitool_merged", "wav")
                                    dest.writeBytes(merged)
                                    dest
                                }
                                outputMime = "audio/wav"
                                outputFile = out
                                statusMsg = "Merged ${mergeUris.size} WAV(s) → ${out.name} (${FileUtils.formatBytes(out.length())})"
                            } catch (e: Exception) {
                                isError = true
                                statusMsg = "Merge failed: ${e.message}"
                            } finally {
                                busy = false
                            }
                        }
                    },
                    enabled = mergeUris.size >= 2 && !busy,
                    modifier = Modifier.fillMaxWidth(),
                ) {
                    if (busy) CircularProgressIndicator(strokeWidth = 2.dp) else Text("Merge WAV Files")
                }
            }

            AudioMode.EXTRACT -> {
                SectionCard {
                    Text("Extract Audio from Video", fontWeight = FontWeight.Bold)
                    Button(onClick = { picker.launch(arrayOf("video/*")) }, modifier = Modifier.fillMaxWidth()) {
                        Text(if (mediaUri == null) "Pick Video File" else "Change: $mediaName")
                    }
                    MutedCaption("Extracts the audio track losslessly as .m4a without re-encoding.")
                }
                Button(
                    onClick = {
                        val uri = mediaUri ?: return@Button
                        busy = true
                        isError = false
                        scope.launch {
                            try {
                                val out = withContext(Dispatchers.IO) {
                                    val dest = FileUtils.uniqueCacheFile(context, "${FileUtils.safeBaseName(mediaName)}_audio", "m4a")
                                    MediaEngine.extractAudio(context, uri, dest)
                                    dest
                                }
                                outputMime = "audio/mp4"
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
                    enabled = mediaUri != null && !busy,
                    modifier = Modifier.fillMaxWidth(),
                ) {
                    if (busy) CircularProgressIndicator(strokeWidth = 2.dp) else Text("Extract Audio (.m4a)")
                }
            }

            AudioMode.WAV_DSP -> {
                SectionCard {
                    Text("WAV Normalize, Speed & Silence Remover", fontWeight = FontWeight.Bold)
                    Button(onClick = { picker.launch(arrayOf("audio/wav", "audio/x-wav", "*/*")) }, modifier = Modifier.fillMaxWidth()) {
                        Text(if (mediaUri == null) "Pick 16-bit PCM .wav File" else "Change: $mediaName")
                    }
                    FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                        FilterChip(selected = wavOp == "normalize", onClick = { wavOp = "normalize" }, label = { Text("Normalize Peak") })
                        FilterChip(selected = wavOp == "speed", onClick = { wavOp = "speed" }, label = { Text("Change Speed") })
                        FilterChip(selected = wavOp == "silence", onClick = { wavOp = "silence" }, label = { Text("Remove Silence") })
                    }
                    if (wavOp == "speed") {
                        Text("Speed: ${"%.2f".format(speedFactor)}×")
                        Slider(value = speedFactor, onValueChange = { speedFactor = it }, valueRange = 0.5f..2.0f)
                    }
                }
                Button(
                    onClick = {
                        val uri = mediaUri ?: return@Button
                        busy = true
                        isError = false
                        scope.launch {
                            try {
                                val out = withContext(Dispatchers.IO) {
                                    val bytes = context.contentResolver.openInputStream(uri)?.use { it.readBytes() } ?: error("Could not read WAV.")
                                    val processed = MediaEngine.processWav(bytes, wavOp, speedFactor)
                                    val dest = FileUtils.uniqueCacheFile(context, "${FileUtils.safeBaseName(mediaName)}_$wavOp", "wav")
                                    dest.writeBytes(processed)
                                    dest
                                }
                                outputMime = "audio/wav"
                                outputFile = out
                                statusMsg = "Processed ($wavOp) → ${out.name} (${FileUtils.formatBytes(out.length())})"
                            } catch (e: Exception) {
                                isError = true
                                statusMsg = "Failed: ${e.message}"
                            } finally {
                                busy = false
                            }
                        }
                    },
                    enabled = mediaUri != null && !busy,
                    modifier = Modifier.fillMaxWidth(),
                ) {
                    if (busy) CircularProgressIndicator(strokeWidth = 2.dp) else Text("Process WAV")
                }
            }

            AudioMode.RECORDER -> {
                SectionCard {
                    Text("Offline Microphone Recorder", fontWeight = FontWeight.Bold)
                    MutedCaption("Records locally to AAC (.m4a).")
                    if (inputDevices.size > 1) {
                        MutedCaption("Input Microphone:")
                        FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                            inputDevices.forEach { dev ->
                                val label = dev.productName?.toString()?.ifBlank { "Mic #${dev.id}" } ?: "Mic #${dev.id}"
                                FilterChip(
                                    selected = selectedMic?.id == dev.id,
                                    onClick = { selectedMic = dev },
                                    label = { Text(label) },
                                )
                            }
                        }
                    }
                    if (isRecording) {
                        MutedCaption("Live Input Level")
                        LinearProgressIndicator(progress = { micLevel }, modifier = Modifier.fillMaxWidth())
                    }
                    Button(
                        onClick = {
                            if (!isRecording) {
                                val hasPerm = ContextCompat.checkSelfPermission(context, Manifest.permission.RECORD_AUDIO) == PackageManager.PERMISSION_GRANTED
                                if (!hasPerm) {
                                    permLauncher.launch(Manifest.permission.RECORD_AUDIO)
                                    return@Button
                                }
                                try {
                                    val dest = FileUtils.uniqueCacheFile(context, "recording", "m4a")
                                    val mr = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
                                        MediaRecorder(context)
                                    } else {
                                        @Suppress("DEPRECATION")
                                        MediaRecorder()
                                    }
                                    mr.setAudioSource(MediaRecorder.AudioSource.MIC)
                                    mr.setOutputFormat(MediaRecorder.OutputFormat.MPEG_4)
                                    mr.setAudioEncoder(MediaRecorder.AudioEncoder.AAC)
                                    mr.setAudioSamplingRate(44100)
                                    mr.setAudioEncodingBitRate(128000)
                                    mr.setOutputFile(dest.absolutePath)
                                    if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.P && selectedMic != null) {
                                        runCatching { mr.setPreferredDevice(selectedMic) }
                                    }
                                    mr.prepare()
                                    mr.start()
                                    recorder = mr
                                    recordFile = dest
                                    isRecording = true
                                    isError = false
                                    statusMsg = "Recording…"
                                } catch (e: Exception) {
                                    isError = true
                                    statusMsg = "Recorder error: ${e.message}"
                                }
                            } else {
                                try {
                                    recorder?.stop()
                                    recorder?.release()
                                } catch (_: Exception) {}
                                recorder = null
                                isRecording = false
                                outputMime = "audio/mp4"
                                outputFile = recordFile
                                statusMsg = "Saved recording: ${recordFile?.name}"
                            }
                        },
                        modifier = Modifier.fillMaxWidth(),
                    ) {
                        Text(if (isRecording) "Stop Recording" else "Start Recording")
                    }
                }
            }

            AudioMode.INFO -> {
                SectionCard {
                    Text("Audio Metadata Inspector", fontWeight = FontWeight.Bold)
                    Button(onClick = { picker.launch(arrayOf("audio/*")) }, modifier = Modifier.fillMaxWidth()) {
                        Text(if (mediaUri == null) "Pick Audio File" else "Change: $mediaName")
                    }
                    meta?.let { info ->
                        MutedCaption("File: $mediaName")
                        MutedCaption("Duration: ${MediaEngine.formatDuration(info.durationMs)}")
                        MutedCaption("MIME: ${info.mimeType.ifBlank { "—" }}")
                        MutedCaption("Bitrate: ${if (info.bitrateBps > 0) "${info.bitrateBps / 1000} kbps" else "—"}")
                        MutedCaption("Title: ${info.title.ifBlank { "—" }}")
                        MutedCaption("Artist: ${info.artist.ifBlank { "—" }}")
                        MutedCaption("Album: ${info.album.ifBlank { "—" }}")
                    }
                }
            }
        }

        statusMsg?.let { StatusBanner(it, isError = isError) }

        outputFile?.let { file ->
            SectionCard {
                Text("Audio Ready: ${file.name}", fontWeight = FontWeight.Bold)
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
