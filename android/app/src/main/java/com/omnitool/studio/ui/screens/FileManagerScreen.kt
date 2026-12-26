package com.omnitool.studio.ui.screens

import android.content.Intent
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
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.documentfile.provider.DocumentFile
import com.omnitool.studio.ui.components.MutedCaption
import com.omnitool.studio.ui.components.SectionCard
import com.omnitool.studio.ui.components.StatusBanner
import com.omnitool.studio.util.FileUtils
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

private data class FileEntry(
    val name: String,
    val size: Long,
    val isDir: Boolean,
    val mime: String,
    val uri: android.net.Uri,
)

@Composable
fun FileManagerScreen() {
    val context = LocalContext.current
    val scope = rememberCoroutineScope()

    var folderName by remember { mutableStateOf("") }
    var entries by remember { mutableStateOf<List<FileEntry>>(emptyList()) }
    var totalBytes by remember { mutableStateOf(0L) }
    var statusMsg by remember { mutableStateOf<String?>(null) }

    val dirPicker = rememberLauncherForActivityResult(ActivityResultContracts.OpenDocumentTree()) { uri ->
        if (uri != null) {
            statusMsg = "Scanning folder…"
            scope.launch {
                val (name, list, sum) = withContext(Dispatchers.IO) {
                    val doc = DocumentFile.fromTreeUri(context, uri)
                    val children = doc?.listFiles().orEmpty().map { f ->
                        FileEntry(
                            name = f.name ?: "(unnamed)",
                            size = if (f.isDirectory) 0L else f.length(),
                            isDir = f.isDirectory,
                            mime = f.type ?: "application/octet-stream",
                            uri = f.uri,
                        )
                    }.sortedWith(compareByDescending<FileEntry> { it.isDir }.thenBy { it.name.lowercase() })
                    Triple(doc?.name ?: "Folder", children, children.sumOf { it.size })
                }
                folderName = name
                entries = list
                totalBytes = sum
                statusMsg = "Loaded ${list.size} item(s) • Total ${FileUtils.formatBytes(sum)}"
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
            Text("Local File Manager & Folder Analyzer", fontWeight = FontWeight.Bold)
            Button(onClick = { dirPicker.launch(null) }, modifier = Modifier.fillMaxWidth()) {
                Text(if (folderName.isEmpty()) "Choose Folder" else "Change Folder ($folderName)")
            }
            if (entries.isNotEmpty()) {
                MutedCaption("${entries.size} item(s) • ${FileUtils.formatBytes(totalBytes)}")
            }
        }

        statusMsg?.let { StatusBanner(it, isError = false) }

        entries.take(150).forEach { item ->
            SectionCard {
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.SpaceBetween,
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    Column(modifier = Modifier.weight(1f)) {
                        Text(
                            text = (if (item.isDir) "📁 " else "📄 ") + item.name,
                            fontWeight = FontWeight.Medium,
                        )
                        MutedCaption(if (item.isDir) "Folder" else "${FileUtils.formatBytes(item.size)} • ${item.mime}")
                    }
                    if (!item.isDir) {
                        OutlinedButton(onClick = {
                            val intent = Intent(Intent.ACTION_SEND).apply {
                                type = item.mime
                                putExtra(Intent.EXTRA_STREAM, item.uri)
                                addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
                            }
                            context.startActivity(Intent.createChooser(intent, "Share ${item.name}"))
                        }) {
                            Text("Share")
                        }
                    }
                }
            }
        }
    }
}
