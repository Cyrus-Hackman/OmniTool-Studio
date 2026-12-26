package com.omnitool.studio.util

import android.content.Context
import android.net.Uri
import android.os.Handler
import android.os.Looper
import android.text.Spannable
import android.text.SpannableString
import android.text.style.ForegroundColorSpan
import androidx.annotation.OptIn
import androidx.media3.common.Effect
import androidx.media3.common.MediaItem
import androidx.media3.common.MimeTypes
import androidx.media3.common.util.UnstableApi
import androidx.media3.effect.OverlayEffect
import androidx.media3.effect.Presentation
import androidx.media3.effect.TextOverlay
import androidx.media3.effect.TextureOverlay
import androidx.media3.transformer.Composition
import androidx.media3.transformer.EditedMediaItem
import androidx.media3.transformer.Effects
import androidx.media3.transformer.ExportException
import androidx.media3.transformer.ExportResult
import androidx.media3.transformer.Transformer
import com.google.common.collect.ImmutableList
import kotlinx.coroutines.suspendCancellableCoroutine
import java.io.File
import kotlin.coroutines.resume
import kotlin.coroutines.resumeWithException

object VideoTransformerHelper {

    @OptIn(UnstableApi::class)
    suspend fun transcodeVideo(
        context: Context,
        inputUri: Uri,
        outputFile: File,
        targetHeight: Int?,     // null = keep original, e.g. 480 / 720 / 1080
        useHevc: Boolean,       // false = H.264, true = H.265/HEVC
        watermarkText: String,  // blank = no watermark
        removeAudio: Boolean = false,
    ): File = suspendCancellableCoroutine { cont ->
        val mainHandler = Handler(Looper.getMainLooper())
        mainHandler.post {
            try {
                val videoEffects = mutableListOf<Effect>()
                if (targetHeight != null && targetHeight > 0) {
                    videoEffects.add(Presentation.createForHeight(targetHeight))
                }
                if (watermarkText.isNotBlank()) {
                    val span = SpannableString(watermarkText).apply {
                        setSpan(
                            ForegroundColorSpan(0xCCFFFFFF.toInt()),
                            0,
                            length,
                            Spannable.SPAN_EXCLUSIVE_EXCLUSIVE,
                        )
                    }
                    val textOverlay: TextureOverlay = TextOverlay.createStaticTextOverlay(span)
                    videoEffects.add(OverlayEffect(ImmutableList.of(textOverlay)))
                }

                val editedItem = EditedMediaItem.Builder(MediaItem.fromUri(inputUri))
                    .setRemoveAudio(removeAudio)
                    .setEffects(Effects(emptyList(), videoEffects))
                    .build()

                val transformer = Transformer.Builder(context)
                    .setVideoMimeType(if (useHevc) MimeTypes.VIDEO_H265 else MimeTypes.VIDEO_H264)
                    .setAudioMimeType(MimeTypes.AUDIO_AAC)
                    .addListener(object : Transformer.Listener {
                        override fun onCompleted(composition: Composition, exportResult: ExportResult) {
                            if (cont.isActive) cont.resume(outputFile)
                        }

                        override fun onError(
                            composition: Composition,
                            exportResult: ExportResult,
                            exportException: ExportException,
                        ) {
                            if (cont.isActive) cont.resumeWithException(exportException)
                        }
                    })
                    .build()

                cont.invokeOnCancellation {
                    mainHandler.post { runCatching { transformer.cancel() } }
                }
                transformer.start(editedItem, outputFile.absolutePath)
            } catch (e: Exception) {
                if (cont.isActive) cont.resumeWithException(e)
            }
        }
    }
}
