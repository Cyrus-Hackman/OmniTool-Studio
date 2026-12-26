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
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalClipboardManager
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.AnnotatedString
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.omnitool.studio.ui.components.MutedCaption
import com.omnitool.studio.ui.components.SectionCard
import com.omnitool.studio.ui.components.StatusBanner
import com.omnitool.studio.util.FileUtils
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import java.security.MessageDigest

@Composable
fun ChecksumScreen() {
    val context = LocalContext.current
    val clipboard = LocalClipboardManager.current
    val scope = rememberCoroutineScope()

    var fileUri by remember { mutableStateOf<Uri?>(null) }
    var fileName by remember { mutableStateOf("") }
    var fileSize by remember { mutableStateOf(0L) }
    var hashes by remember { mutableStateOf<Map<String, String>>(emptyMap()) }
    var expectedHash by remember { mutableStateOf("") }
    var busy by remember { mutableStateOf(false) }
    var errorMsg by remember { mutableStateOf<String?>(null) }

    val picker = rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()) { uri ->
        if (uri != null) {
            fileUri = uri
            fileName = FileUtils.getFileName(context, uri)
            fileSize = FileUtils.getFileSize(context, uri)
            hashes = emptyMap()
            errorMsg = null
            busy = true
            scope.launch {
                try {
                    hashes = withContext(Dispatchers.IO) {
                        val algos = listOf("MD5", "SHA-1", "SHA-256", "SHA-512")
                        val digests = algos.associateWith { MessageDigest.getInstance(it) }
                        val buffer = ByteArray(64 * 1024)
                        context.contentResolver.openInputStream(uri)?.use { inp ->
                            while (true) {
                                val read = inp.read(buffer)
                                if (read <= 0) break
                                digests.values.forEach { it.update(buffer, 0, read) }
                            }
                        } ?: error("Could not read file.")
                        digests.mapValues { (_, md) ->
                            md.digest().joinToString("") { "%02x".format(it) }
                        }
                    }
                } catch (e: Exception) {
                    errorMsg = "Error: ${e.message}"
                } finally {
                    busy = false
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
        SectionCard {
            Text("File Integrity Checker", fontWeight = FontWeight.Bold)
            Button(
                onClick = { picker.launch(arrayOf("*/*")) },
                modifier = Modifier.fillMaxWidth(),
            ) {
                Text(if (fileUri == null) "Pick File to Hash" else "Change File")
            }
            if (fileUri != null) {
                MutedCaption("$fileName (${FileUtils.formatBytes(fileSize)})")
            }
            if (busy) {
                CircularProgressIndicator(strokeWidth = 2.dp)
            }
        }

        errorMsg?.let { StatusBanner(it, isError = true) }

        if (hashes.isNotEmpty()) {
            hashes.forEach { (algo, digest) ->
                SectionCard {
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.SpaceBetween,
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        Text(algo, fontWeight = FontWeight.Bold)
                        OutlinedButton(onClick = { clipboard.setText(AnnotatedString(digest)) }) {
                            Text("Copy")
                        }
                    }
                    Text(
                        text = digest,
                        fontFamily = FontFamily.Monospace,
                        fontSize = 11.sp,
                    )
                }
            }

            SectionCard {
                Text("Verify Expected Hash", fontWeight = FontWeight.Bold)
                OutlinedTextField(
                    value = expectedHash,
                    onValueChange = { expectedHash = it.trim() },
                    label = { Text("Paste MD5 / SHA-1 / SHA-256 / SHA-512") },
                    modifier = Modifier.fillMaxWidth(),
                    singleLine = true,
                )
                if (expectedHash.isNotEmpty()) {
                    val normalized = expectedHash.lowercase()
                    val matched = hashes.entries.firstOrNull { it.value == normalized }
                    if (matched != null) {
                        StatusBanner("✓ MATCH (${matched.key})", isError = false)
                    } else {
                        StatusBanner("✗ MISMATCH — hash does not match any computed digest.", isError = true)
                    }
                }
            }
        }
    }
}
