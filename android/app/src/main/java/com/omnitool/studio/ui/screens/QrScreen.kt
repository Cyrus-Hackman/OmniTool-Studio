package com.omnitool.studio.ui.screens

import android.graphics.Bitmap
import android.graphics.Color
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.FilterChip
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import com.google.zxing.BarcodeFormat
import com.google.zxing.MultiFormatWriter
import com.omnitool.studio.ui.components.SectionCard
import com.omnitool.studio.ui.components.StatusBanner
import com.omnitool.studio.util.FileUtils
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import java.io.FileOutputStream

@Composable
fun QrScreen() {
    val context = LocalContext.current
    val scope = rememberCoroutineScope()

    var content by remember { mutableStateOf("https://github.com/Cyrus-Hackman/OmniTool-Studio") }
    var sizePx by remember { mutableIntStateOf(768) }
    var qrBitmap by remember { mutableStateOf<Bitmap?>(null) }
    var statusMsg by remember { mutableStateOf<String?>(null) }
    var isError by remember { mutableStateOf(false) }

    fun generateQr(text: String, px: Int): Bitmap {
        val matrix = MultiFormatWriter().encode(text, BarcodeFormat.QR_CODE, px, px)
        val bmp = Bitmap.createBitmap(px, px, Bitmap.Config.ARGB_8888)
        for (y in 0 until px) {
            for (x in 0 until px) {
                bmp.setPixel(x, y, if (matrix.get(x, y)) Color.BLACK else Color.WHITE)
            }
        }
        return bmp
    }

    fun generateQrSvg(text: String): String {
        val matrix = MultiFormatWriter().encode(text, BarcodeFormat.QR_CODE, 0, 0)
        val w = matrix.width
        val h = matrix.height
        val sb = StringBuilder()
        sb.append("""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 $w $h" shape-rendering="crispEdges">""")
        sb.append("""<rect width="$w" height="$h" fill="#FFFFFF"/>""")
        for (y in 0 until h) {
            for (x in 0 until w) {
                if (matrix.get(x, y)) {
                    sb.append("""<rect x="$x" y="$y" width="1" height="1" fill="#000000"/>""")
                }
            }
        }
        sb.append("</svg>")
        return sb.toString()
    }

    Column(
        modifier = Modifier
            .fillMaxSize()
            .verticalScroll(rememberScrollState())
            .padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        SectionCard {
            Text("QR Code Content", fontWeight = FontWeight.Bold)
            OutlinedTextField(
                value = content,
                onValueChange = { content = it },
                label = { Text("Text, URL, Wi-Fi string, etc.") },
                modifier = Modifier.fillMaxWidth(),
                maxLines = 4,
            )
            Text("Resolution")
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                listOf(512, 768, 1024).forEach { s ->
                    FilterChip(
                        selected = sizePx == s,
                        onClick = { sizePx = s },
                        label = { Text("${s}px") },
                    )
                }
            }
            Button(
                onClick = {
                    if (content.isBlank()) {
                        isError = true
                        statusMsg = "Enter text or a URL first."
                        return@Button
                    }
                    scope.launch {
                        try {
                            qrBitmap = withContext(Dispatchers.IO) { generateQr(content, sizePx) }
                            statusMsg = null
                        } catch (e: Exception) {
                            isError = true
                            statusMsg = "Failed: ${e.message}"
                        }
                    }
                },
                modifier = Modifier.fillMaxWidth(),
            ) {
                Text("Generate QR Code")
            }
        }

        statusMsg?.let { StatusBanner(it, isError = isError) }

        qrBitmap?.let { bmp ->
            SectionCard {
                Box(
                    modifier = Modifier
                        .fillMaxWidth()
                        .padding(vertical = 8.dp),
                    contentAlignment = Alignment.Center,
                ) {
                    Image(
                        bitmap = bmp.asImageBitmap(),
                        contentDescription = "Generated QR Code",
                        modifier = Modifier
                            .size(220.dp)
                            .clip(RoundedCornerShape(12.dp))
                            .background(androidx.compose.ui.graphics.Color.White)
                            .padding(8.dp),
                    )
                }
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                ) {
                    Button(
                        onClick = {
                            scope.launch {
                                try {
                                    val loc = withContext(Dispatchers.IO) {
                                        val tmp = FileUtils.uniqueCacheFile(context, "omnitool_qr", "png")
                                        FileOutputStream(tmp).use { bmp.compress(Bitmap.CompressFormat.PNG, 100, it) }
                                        FileUtils.saveToPublicStorage(context, tmp, tmp.name, "image/png", isImage = true)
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
                        Text("Save PNG")
                    }
                    OutlinedButton(
                        onClick = {
                            scope.launch {
                                try {
                                    val loc = withContext(Dispatchers.IO) {
                                        val tmp = FileUtils.uniqueCacheFile(context, "omnitool_qr", "svg")
                                        tmp.writeText(generateQrSvg(content))
                                        FileUtils.saveToPublicStorage(context, tmp, tmp.name, "image/svg+xml", isImage = false)
                                    }
                                    isError = false
                                    statusMsg = "Saved SVG to $loc"
                                } catch (e: Exception) {
                                    isError = true
                                    statusMsg = "SVG save failed: ${e.message}"
                                }
                            }
                        },
                        modifier = Modifier.weight(1f),
                    ) {
                        Text("Save SVG")
                    }
                    OutlinedButton(
                        onClick = {
                            scope.launch {
                                try {
                                    val tmp = withContext(Dispatchers.IO) {
                                        FileUtils.uniqueCacheFile(context, "omnitool_qr", "png").also { f ->
                                            FileOutputStream(f).use { bmp.compress(Bitmap.CompressFormat.PNG, 100, it) }
                                        }
                                    }
                                    FileUtils.shareFile(context, tmp, "image/png")
                                } catch (e: Exception) {
                                    isError = true
                                    statusMsg = "Share failed: ${e.message}"
                                }
                            }
                        },
                        modifier = Modifier.weight(1f),
                    ) {
                        Text("Share")
                    }
                }
            }
        }
    }
}
