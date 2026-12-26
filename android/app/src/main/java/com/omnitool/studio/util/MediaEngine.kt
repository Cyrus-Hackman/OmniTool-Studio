package com.omnitool.studio.util

import android.content.Context
import android.graphics.Bitmap
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Paint
import android.media.MediaCodec
import android.media.MediaExtractor
import android.media.MediaFormat
import android.media.MediaMetadataRetriever
import android.media.MediaMuxer
import android.net.Uri
import java.io.File
import java.io.FileOutputStream
import java.nio.ByteBuffer
import java.nio.ByteOrder
import kotlin.math.abs
import kotlin.math.max
import kotlin.math.min
import kotlin.math.roundToInt

data class MediaMeta(
    val durationMs: Long,
    val width: Int,
    val height: Int,
    val bitrateBps: Long,
    val mimeType: String,
    val title: String,
    val artist: String,
    val album: String,
    val hasVideo: Boolean,
    val hasAudio: Boolean,
)

object MediaEngine {

    fun inspectMedia(context: Context, uri: Uri): MediaMeta {
        val mmr = MediaMetadataRetriever()
        return try {
            mmr.setDataSource(context, uri)
            val dur = mmr.extractMetadata(MediaMetadataRetriever.METADATA_KEY_DURATION)?.toLongOrNull() ?: 0L
            val w = mmr.extractMetadata(MediaMetadataRetriever.METADATA_KEY_VIDEO_WIDTH)?.toIntOrNull() ?: 0
            val h = mmr.extractMetadata(MediaMetadataRetriever.METADATA_KEY_VIDEO_HEIGHT)?.toIntOrNull() ?: 0
            val br = mmr.extractMetadata(MediaMetadataRetriever.METADATA_KEY_BITRATE)?.toLongOrNull() ?: 0L
            val mime = mmr.extractMetadata(MediaMetadataRetriever.METADATA_KEY_MIMETYPE) ?: ""
            val title = mmr.extractMetadata(MediaMetadataRetriever.METADATA_KEY_TITLE) ?: ""
            val artist = mmr.extractMetadata(MediaMetadataRetriever.METADATA_KEY_ARTIST) ?: ""
            val album = mmr.extractMetadata(MediaMetadataRetriever.METADATA_KEY_ALBUM) ?: ""
            val hasV = mmr.extractMetadata(MediaMetadataRetriever.METADATA_KEY_HAS_VIDEO) == "yes"
            val hasA = mmr.extractMetadata(MediaMetadataRetriever.METADATA_KEY_HAS_AUDIO) == "yes"
            MediaMeta(dur, w, h, br, mime, title, artist, album, hasV, hasA)
        } finally {
            mmr.release()
        }
    }

    fun formatDuration(ms: Long): String {
        val totalSec = (ms / 1000L).coerceAtLeast(0L)
        val h = totalSec / 3600
        val m = (totalSec % 3600) / 60
        val s = totalSec % 60
        return if (h > 0) "%d:%02d:%02d".format(h, m, s) else "%02d:%02d".format(m, s)
    }

    /**
     * Losslessly trim video or audio (stream copy via MediaExtractor + MediaMuxer).
     */
    fun trimMedia(
        context: Context,
        inputUri: Uri,
        outputFile: File,
        startMs: Long,
        endMs: Long,
        includeVideo: Boolean,
        includeAudio: Boolean,
        onProgress: (Float) -> Unit = {},
    ) {
        val extractor = MediaExtractor()
        var muxer: MediaMuxer? = null
        try {
            extractor.setDataSource(context, inputUri, null)
            muxer = MediaMuxer(outputFile.absolutePath, MediaMuxer.OutputFormat.MUXER_OUTPUT_MPEG_4)

            val trackMap = HashMap<Int, Int>()
            var maxBufferSize = 256 * 1024

            for (i in 0 until extractor.trackCount) {
                val format = extractor.getTrackFormat(i)
                val mime = format.getString(MediaFormat.KEY_MIME) ?: continue
                val keep = (includeVideo && mime.startsWith("video/")) ||
                    (includeAudio && mime.startsWith("audio/"))
                if (keep) {
                    extractor.selectTrack(i)
                    trackMap[i] = muxer.addTrack(format)
                    if (format.containsKey(MediaFormat.KEY_MAX_INPUT_SIZE)) {
                        maxBufferSize = max(maxBufferSize, format.getInteger(MediaFormat.KEY_MAX_INPUT_SIZE))
                    }
                }
            }
            if (trackMap.isEmpty()) error("No compatible audio/video tracks found.")

            muxer.start()
            val startUs = (startMs * 1000L).coerceAtLeast(0L)
            val endUs = if (endMs > startMs) endMs * 1000L else Long.MAX_VALUE
            val totalUs = (endUs - startUs).coerceAtLeast(1L)

            if (startUs > 0L) {
                extractor.seekTo(startUs, MediaExtractor.SEEK_TO_CLOSEST_SYNC)
            }

            val buffer = ByteBuffer.allocate(maxBufferSize)
            val info = MediaCodec.BufferInfo()
            var baseTimeUs = -1L

            while (true) {
                info.offset = 0
                val size = extractor.readSampleData(buffer, 0)
                if (size < 0) break
                val sampleTimeUs = extractor.sampleTime
                if (sampleTimeUs > endUs) break
                if (sampleTimeUs >= startUs) {
                    val dstTrack = trackMap[extractor.sampleTrackIndex]
                    if (dstTrack != null) {
                        if (baseTimeUs < 0L) baseTimeUs = sampleTimeUs
                        info.size = size
                        info.presentationTimeUs = (sampleTimeUs - baseTimeUs).coerceAtLeast(0L)
                        info.flags = extractor.sampleFlags
                        muxer.writeSampleData(dstTrack, buffer, info)
                        if (endUs != Long.MAX_VALUE) {
                            onProgress(((sampleTimeUs - startUs).toFloat() / totalUs.toFloat()).coerceIn(0f, 0.99f))
                        }
                    }
                }
                extractor.advance()
            }
            onProgress(1f)
        } finally {
            try { muxer?.stop() } catch (_: Exception) {}
            try { muxer?.release() } catch (_: Exception) {}
            extractor.release()
        }
    }

    /**
     * Extract audio track from video without re-encoding (.m4a container).
     */
    fun extractAudio(
        context: Context,
        inputUri: Uri,
        outputFile: File,
        onProgress: (Float) -> Unit = {},
    ) {
        val meta = inspectMedia(context, inputUri)
        if (!meta.hasAudio) error("This file does not contain an audio track.")
        trimMedia(
            context = context,
            inputUri = inputUri,
            outputFile = outputFile,
            startMs = 0L,
            endMs = meta.durationMs,
            includeVideo = false,
            includeAudio = true,
            onProgress = onProgress,
        )
    }

    /**
     * Capture a single video frame at timeMs as PNG or JPEG.
     */
    fun captureFrame(context: Context, inputUri: Uri, timeMs: Long, outputFile: File, isPng: Boolean): Pair<Int, Int> {
        val mmr = MediaMetadataRetriever()
        try {
            mmr.setDataSource(context, inputUri)
            val frame = mmr.getFrameAtTime(timeMs * 1000L, MediaMetadataRetriever.OPTION_CLOSEST)
                ?: error("Could not decode frame at ${formatDuration(timeMs)}.")
            try {
                FileOutputStream(outputFile).use { out ->
                    val fmt = if (isPng) Bitmap.CompressFormat.PNG else Bitmap.CompressFormat.JPEG
                    frame.compress(fmt, 92, out)
                }
                return frame.width to frame.height
            } finally {
                frame.recycle()
            }
        } finally {
            mmr.release()
        }
    }

    /**
     * Generate a contact/thumbnail sheet grid (e.g. 3x3 = 9 frames evenly spaced).
     */
    fun generateThumbnailSheet(
        context: Context,
        inputUri: Uri,
        outputFile: File,
        cols: Int = 3,
        rows: Int = 3,
    ) {
        val mmr = MediaMetadataRetriever()
        try {
            mmr.setDataSource(context, inputUri)
            val durMs = mmr.extractMetadata(MediaMetadataRetriever.METADATA_KEY_DURATION)?.toLongOrNull() ?: 1000L
            val cellW = 360
            val cellH = 210
            val sheet = Bitmap.createBitmap(cols * cellW, rows * cellH, Bitmap.Config.ARGB_8888)
            val canvas = Canvas(sheet)
            canvas.drawColor(Color.parseColor("#0F172A"))
            val labelPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
                color = Color.WHITE
                textSize = 20f
                setShadowLayer(4f, 1f, 1f, Color.BLACK)
            }
            val total = cols * rows
            for (i in 0 until total) {
                val tMs = ((durMs.toDouble() * (i + 0.5)) / total).toLong()
                val bmp = mmr.getFrameAtTime(tMs * 1000L, MediaMetadataRetriever.OPTION_CLOSEST_SYNC) ?: continue
                val c = i % cols
                val r = i / cols
                val x = c * cellW
                val y = r * cellH
                val scaled = Bitmap.createScaledBitmap(bmp, cellW - 8, cellH - 8, true)
                bmp.recycle()
                canvas.drawBitmap(scaled, (x + 4).toFloat(), (y + 4).toFloat(), null)
                scaled.recycle()
                canvas.drawText(formatDuration(tMs), (x + 12).toFloat(), (y + cellH - 14).toFloat(), labelPaint)
            }
            FileOutputStream(outputFile).use { sheet.compress(Bitmap.CompressFormat.JPEG, 90, it) }
            sheet.recycle()
        } finally {
            mmr.release()
        }
    }

    /**
     * Convert a selected video segment into an animated GIF using pure-Kotlin GIF89a encoding.
     */
    fun videoToGif(
        context: Context,
        inputUri: Uri,
        outputFile: File,
        startMs: Long,
        endMs: Long,
        targetWidth: Int,
        fps: Int,
        onProgress: (Float) -> Unit = {},
    ): Int {
        val mmr = MediaMetadataRetriever()
        try {
            mmr.setDataSource(context, inputUri)
            val durMs = mmr.extractMetadata(MediaMetadataRetriever.METADATA_KEY_DURATION)?.toLongOrNull() ?: 1000L
            val safeStart = startMs.coerceIn(0L, durMs)
            val safeEnd = endMs.coerceIn(safeStart + 200L, durMs)
            val safeFps = fps.coerceIn(2, 12)
            val stepMs = 1000L / safeFps
            val delayCs = (100 / safeFps).coerceAtLeast(5)
            val frameTimes = mutableListOf<Long>()
            var t = safeStart
            while (t <= safeEnd && frameTimes.size < 90) {
                frameTimes.add(t)
                t += stepMs
            }

            FileOutputStream(outputFile).use { fos ->
                val encoder = SimpleGifEncoder(fos)
                var initialized = false
                frameTimes.forEachIndexed { idx, ms ->
                    val raw = mmr.getFrameAtTime(ms * 1000L, MediaMetadataRetriever.OPTION_CLOSEST)
                    if (raw != null) {
                        val w = min(targetWidth, raw.width).coerceAtLeast(64)
                        val h = ((raw.height.toDouble() / raw.width) * w).roundToInt().coerceAtLeast(64)
                        if (!initialized) {
                            encoder.start(w, h)
                            initialized = true
                        }
                        val scaled = Bitmap.createScaledBitmap(raw, w, h, true)
                        raw.recycle()
                        encoder.addFrame(scaled, delayCs)
                        scaled.recycle()
                    }
                    onProgress((idx + 1).toFloat() / frameTimes.size.coerceAtLeast(1))
                }
                encoder.finish()
            }
            return frameTimes.size
        } finally {
            mmr.release()
        }
    }

    /**
     * Pure-Kotlin WAV DSP helper: peak normalize, speed change (resampling), or silence removal.
     */
    fun processWav(
        inputBytes: ByteArray,
        mode: String, // "normalize" | "speed" | "silence"
        speedFactor: Float = 1.25f,
    ): ByteArray {
        if (inputBytes.size < 44) error("File is not a valid 16-bit PCM WAV.")
        val header = ByteBuffer.wrap(inputBytes, 0, 44).order(ByteOrder.LITTLE_ENDIAN)
        val riff = String(inputBytes, 0, 4, Charsets.US_ASCII)
        if (riff != "RIFF") error("Only uncompressed PCM .wav files are supported for DSP processing.")
        val channels = header.getShort(22).toInt()
        val sampleRate = header.getInt(24)
        val bitsPerSample = header.getShort(34).toInt()
        if (bitsPerSample != 16 || channels < 1) error("Only 16-bit PCM WAV files are supported.")

        // Locate "data" chunk
        var offset = 12
        var dataSize = 0
        while (offset + 8 <= inputBytes.size) {
            val chunkId = String(inputBytes, offset, 4, Charsets.US_ASCII)
            val chunkSize = ByteBuffer.wrap(inputBytes, offset + 4, 4).order(ByteOrder.LITTLE_ENDIAN).int
            if (chunkId == "data") {
                offset += 8
                dataSize = min(chunkSize, inputBytes.size - offset)
                break
            }
            offset += 8 + chunkSize
        }
        if (dataSize <= 0) error("No PCM data chunk found in WAV.")

        val sampleCount = dataSize / 2
        val samples = ShortArray(sampleCount)
        ByteBuffer.wrap(inputBytes, offset, dataSize).order(ByteOrder.LITTLE_ENDIAN).asShortBuffer().get(samples)

        val outSamples: ShortArray = when (mode) {
            "normalize" -> {
                var peak = 1
                for (s in samples) {
                    val a = abs(s.toInt())
                    if (a > peak) peak = a
                }
                val gain = (31000.0 / peak).coerceAtMost(12.0)
                ShortArray(samples.size) { i -> (samples[i] * gain).roundToInt().coerceIn(-32768, 32767).toShort() }
            }
            "speed" -> {
                val safeSpeed = speedFactor.coerceIn(0.5f, 2.5f)
                val frames = samples.size / channels
                val newFrames = max(1, (frames / safeSpeed).roundToInt())
                val res = ShortArray(newFrames * channels)
                for (nf in 0 until newFrames) {
                    val srcFrame = min(frames - 1, (nf * safeSpeed).toInt())
                    for (c in 0 until channels) {
                        res[nf * channels + c] = samples[srcFrame * channels + c]
                    }
                }
                res
            }
            "silence" -> {
                val threshold = 450
                val kept = ArrayList<Short>(samples.size)
                val blockFrames = max(1, sampleRate / 50) // 20ms windows
                val frames = samples.size / channels
                var f = 0
                while (f < frames) {
                    val endF = min(frames, f + blockFrames)
                    var loud = false
                    for (ff in f until endF) {
                        for (c in 0 until channels) {
                            if (abs(samples[ff * channels + c].toInt()) > threshold) {
                                loud = true
                                break
                            }
                        }
                        if (loud) break
                    }
                    if (loud) {
                        for (ff in f until endF) {
                            for (c in 0 until channels) kept.add(samples[ff * channels + c])
                        }
                    }
                    f = endF
                }
                if (kept.isEmpty()) samples else kept.toShortArray()
            }
            else -> samples
        }

        val outDataBytes = outSamples.size * 2
        val outBuf = ByteBuffer.allocate(44 + outDataBytes).order(ByteOrder.LITTLE_ENDIAN)
        outBuf.put("RIFF".toByteArray(Charsets.US_ASCII))
        outBuf.putInt(36 + outDataBytes)
        outBuf.put("WAVE".toByteArray(Charsets.US_ASCII))
        outBuf.put("fmt ".toByteArray(Charsets.US_ASCII))
        outBuf.putInt(16)
        outBuf.putShort(1) // PCM
        outBuf.putShort(channels.toShort())
        outBuf.putInt(sampleRate)
        outBuf.putInt(sampleRate * channels * 2)
        outBuf.putShort((channels * 2).toShort())
        outBuf.putShort(16)
        outBuf.put("data".toByteArray(Charsets.US_ASCII))
        outBuf.putInt(outDataBytes)
        outBuf.asShortBuffer().put(outSamples)
        return outBuf.array()
    }
}
