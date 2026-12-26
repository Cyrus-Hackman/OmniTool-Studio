package com.omnitool.studio.ui.screens

import android.content.Intent
import android.media.MediaCodecList
import android.net.Uri
import android.os.Build
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.FilterChip
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.omnitool.studio.OmniScreen
import com.omnitool.studio.data.AppDatabase
import com.omnitool.studio.data.HistoryEntry
import com.omnitool.studio.data.ProcessingQueue
import com.omnitool.studio.data.QueueStatus
import com.omnitool.studio.ui.components.MutedCaption
import com.omnitool.studio.ui.components.SectionCard
import com.omnitool.studio.ui.components.StatusBanner
import com.omnitool.studio.util.AppLogger
import com.omnitool.studio.util.FileUtils
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URL

private const val CURRENT_VERSION = "1.6.0"
private const val LATEST_RELEASE_API = "https://api.github.com/repos/Cyrus-Hackman/OmniTool-Studio/releases/latest"

private fun isNewerVersion(remoteTag: String, localVersion: String): Boolean {
    val r = remoteTag.trim().removePrefix("v").split(".").mapNotNull { it.toIntOrNull() }
    val l = localVersion.trim().removePrefix("v").split(".").mapNotNull { it.toIntOrNull() }
    val maxLen = maxOf(r.size, l.size)
    for (i in 0 until maxLen) {
        val rv = r.getOrElse(i) { 0 }
        val lv = l.getOrElse(i) { 0 }
        if (rv != lv) return rv > lv
    }
    return false
}

private fun checkLatestRelease(): Pair<String, String?> {
    val conn = (URL(LATEST_RELEASE_API).openConnection() as HttpURLConnection).apply {
        requestMethod = "GET"
        connectTimeout = 8000
        readTimeout = 8000
        setRequestProperty("Accept", "application/vnd.github+json")
        setRequestProperty("User-Agent", "OmniToolStudio-Android/$CURRENT_VERSION")
    }
    try {
        val code = conn.responseCode
        if (code != 200) throw IllegalStateException("GitHub API returned HTTP $code")
        val body = conn.inputStream.bufferedReader().use { it.readText() }
        val json = JSONObject(body)
        val tag = json.optString("tag_name", "")
        val htmlUrl = json.optString("html_url", "https://github.com/Cyrus-Hackman/OmniTool-Studio/releases")
        return tag to htmlUrl
    } finally {
        conn.disconnect()
    }
}

private fun listHardwareEncoders(): List<String> {
    val list = MediaCodecList(MediaCodecList.REGULAR_CODECS).codecInfos
    return list.filter { it.isEncoder }
        .flatMap { info ->
            info.supportedTypes
                .filter { it.startsWith("video/") || it.startsWith("audio/") }
                .map { mime ->
                    val kind = if (Build.VERSION.SDK_INT >= 29 && info.isHardwareAccelerated) "HW" else "SW"
                    "[$kind] $mime — ${info.name}"
                }
        }
        .distinct()
        .sorted()
}

@Composable
fun QueueScreen() {
    val context = LocalContext.current
    val tasks by ProcessingQueue.tasks.collectAsState()

    Column(
        modifier = Modifier
            .fillMaxSize()
            .verticalScroll(rememberScrollState())
            .padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.SpaceBetween,
            verticalAlignment = Alignment.CenterVertically,
        ) {
            Text("Queue (${tasks.size} job(s))", fontWeight = FontWeight.Bold)
            OutlinedButton(onClick = { ProcessingQueue.clearFinished() }) {
                Text("Clear Finished")
            }
        }

        if (tasks.isEmpty()) {
            SectionCard {
                MutedCaption("No background jobs yet. Start a conversion, edit, or merge to monitor progress here.")
            }
        } else {
            tasks.forEach { task ->
                SectionCard {
                    Row(modifier = Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
                        Text(task.title, fontWeight = FontWeight.Bold, modifier = Modifier.weight(1f))
                        MutedCaption("${task.status.label} • ${task.createdAt}")
                    }
                    MutedCaption(task.toolName)
                    if (task.status == QueueStatus.RUNNING || task.status == QueueStatus.QUEUED) {
                        LinearProgressIndicator(progress = { task.progress }, modifier = Modifier.fillMaxWidth())
                        OutlinedButton(onClick = { ProcessingQueue.cancel(task.id) }) {
                            Text("Cancel")
                        }
                    }
                    if (task.details.isNotBlank()) {
                        MutedCaption(task.details)
                    }
                    task.outputFile?.let { f ->
                        if (f.exists()) {
                            OutlinedButton(onClick = { FileUtils.shareFile(context, f, task.mimeType) }) {
                                Text("Share Output")
                            }
                        }
                    }
                }
            }
        }
    }
}

@Composable
fun HistoryScreen() {
    val context = LocalContext.current
    var entries by remember { mutableStateOf<List<HistoryEntry>>(emptyList()) }

    fun reload() {
        entries = AppDatabase.get(context).getHistory()
    }

    LaunchedEffect(Unit) { reload() }

    Column(
        modifier = Modifier
            .fillMaxSize()
            .verticalScroll(rememberScrollState())
            .padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.SpaceBetween,
            verticalAlignment = Alignment.CenterVertically,
        ) {
            Text("History (${entries.size})", fontWeight = FontWeight.Bold)
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                OutlinedButton(onClick = { reload() }) { Text("Refresh") }
                OutlinedButton(onClick = {
                    AppDatabase.get(context).clearHistory()
                    reload()
                }) { Text("Clear") }
            }
        }

        if (entries.isEmpty()) {
            SectionCard { MutedCaption("No processed files recorded yet.") }
        } else {
            entries.forEach { e ->
                SectionCard {
                    Row(modifier = Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
                        Text(e.tool, fontWeight = FontWeight.Bold)
                        MutedCaption(e.status)
                    }
                    if (e.inputName.isNotBlank()) MutedCaption("Input: ${e.inputName}")
                    if (e.outputName.isNotBlank()) MutedCaption("Output: ${e.outputName}")
                    if (e.details.isNotBlank()) MutedCaption(e.details)
                    MutedCaption(e.timestamp)
                }
            }
        }
    }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
fun SettingsScreen(
    darkTheme: Boolean,
    onToggleTheme: (Boolean) -> Unit,
) {
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    val db = remember { AppDatabase.get(context) }

    var startupPage by remember { mutableStateOf(db.getSetting("startup_page", OmniScreen.HOME.name)) }
    var overwritePolicy by remember { mutableStateOf(db.getSetting("overwrite_policy", "rename")) }
    var statusMsg by remember { mutableStateOf<String?>(null) }
    var statusError by remember { mutableStateOf(false) }

    var showLogDialog by remember { mutableStateOf(false) }
    var logText by remember { mutableStateOf("") }

    var showCodecsDialog by remember { mutableStateOf(false) }
    var encodersList by remember { mutableStateOf<List<String>>(emptyList()) }

    var checkingUpdate by remember { mutableStateOf(false) }
    var updateReleaseUrl by remember { mutableStateOf<String?>(null) }

    Column(
        modifier = Modifier
            .fillMaxSize()
            .verticalScroll(rememberScrollState())
            .padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        SectionCard {
            Text("Appearance & Startup", fontWeight = FontWeight.Bold)
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Column {
                    Text("Dark Theme")
                    MutedCaption("Matches desktop OmniTool Studio")
                }
                Switch(checked = darkTheme, onCheckedChange = onToggleTheme)
            }
            Text("Startup Page")
            FlowRow(
                horizontalArrangement = Arrangement.spacedBy(8.dp),
                verticalArrangement = Arrangement.spacedBy(6.dp),
            ) {
                listOf(
                    OmniScreen.HOME to "Home",
                    OmniScreen.IMAGE to "Images",
                    OmniScreen.PDF to "PDF",
                    OmniScreen.AUDIO to "Audio",
                    OmniScreen.VIDEO to "Video",
                    OmniScreen.QUEUE to "Queue",
                ).forEach { (scr, lbl) ->
                    FilterChip(
                        selected = startupPage == scr.name,
                        onClick = {
                            startupPage = scr.name
                            db.setSetting("startup_page", scr.name)
                            statusError = false
                            statusMsg = "Startup page set to $lbl."
                        },
                        label = { Text(lbl) },
                    )
                }
            }
            Text("Output Overwrite Policy")
            FlowRow(
                horizontalArrangement = Arrangement.spacedBy(8.dp),
                verticalArrangement = Arrangement.spacedBy(6.dp),
            ) {
                listOf("rename" to "Auto-Rename", "overwrite" to "Overwrite", "skip" to "Skip").forEach { (key, lbl) ->
                    FilterChip(
                        selected = overwritePolicy == key,
                        onClick = {
                            overwritePolicy = key
                            db.setSetting("overwrite_policy", key)
                            statusError = false
                            statusMsg = "Overwrite policy set to $lbl."
                        },
                        label = { Text(lbl) },
                    )
                }
            }
        }

        SectionCard {
            Text("Device, Logs & Diagnostics", fontWeight = FontWeight.Bold)
            MutedCaption("Device: ${Build.MANUFACTURER} ${Build.MODEL}")
            MutedCaption("Android: ${Build.VERSION.RELEASE} (API ${Build.VERSION.SDK_INT})")
            MutedCaption("Outputs saved to: Downloads/OmniTool-Output & Pictures/OmniTool-Output")
            Row(modifier = Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                OutlinedButton(
                    onClick = {
                        logText = AppLogger.readTail(context)
                        showLogDialog = true
                    },
                    modifier = Modifier.weight(1f),
                ) { Text("View Log") }
                OutlinedButton(
                    onClick = {
                        encodersList = listHardwareEncoders()
                        showCodecsDialog = true
                    },
                    modifier = Modifier.weight(1f),
                ) { Text("Codecs") }
            }
            OutlinedButton(
                onClick = {
                    db.clearHistory()
                    statusError = false
                    statusMsg = "Processing history cleared."
                },
                modifier = Modifier.fillMaxWidth(),
            ) { Text("Clear Processing History") }
        }

        SectionCard {
            Text("About & Updates", fontWeight = FontWeight.Bold)
            MutedCaption("Version: $CURRENT_VERSION • Android")
            MutedCaption("Developer: Cyrus Hackman")
            MutedCaption("Email: cyrusapenteng11@gmail.com")
            MutedCaption("License: MIT License")
            Button(
                enabled = !checkingUpdate,
                onClick = {
                    checkingUpdate = true
                    updateReleaseUrl = null
                    scope.launch {
                        try {
                            val (tag, url) = withContext(Dispatchers.IO) { checkLatestRelease() }
                            if (tag.isNotBlank() && isNewerVersion(tag, CURRENT_VERSION)) {
                                statusError = false
                                statusMsg = "Update available: $tag (current: v$CURRENT_VERSION)"
                                updateReleaseUrl = url
                            } else {
                                statusError = false
                                statusMsg = "You're up to date (v$CURRENT_VERSION)."
                            }
                        } catch (e: Exception) {
                            statusError = true
                            statusMsg = "Update check failed: ${e.message}"
                        } finally {
                            checkingUpdate = false
                        }
                    }
                },
                modifier = Modifier.fillMaxWidth(),
            ) {
                Text(if (checkingUpdate) "Checking…" else "Check for Updates")
            }
            updateReleaseUrl?.let { url ->
                OutlinedButton(
                    onClick = { context.startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(url))) },
                    modifier = Modifier.fillMaxWidth(),
                ) { Text("Open Release Page") }
            }
            Row(modifier = Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                OutlinedButton(
                    onClick = {
                        context.startActivity(Intent(Intent.ACTION_VIEW, Uri.parse("https://github.com/Cyrus-Hackman/OmniTool-Studio")))
                    },
                    modifier = Modifier.weight(1f),
                ) { Text("GitHub") }
                OutlinedButton(
                    onClick = {
                        context.startActivity(Intent(Intent.ACTION_SENDTO, Uri.parse("mailto:cyrusapenteng11@gmail.com")))
                    },
                    modifier = Modifier.weight(1f),
                ) { Text("Email") }
            }
        }

        statusMsg?.let { StatusBanner(it, isError = statusError) }
    }

    if (showLogDialog) {
        AlertDialog(
            onDismissRequest = { showLogDialog = false },
            title = { Text("Application Log (omnitool.log)") },
            text = {
                Column(
                    modifier = Modifier
                        .heightIn(max = 360.dp)
                        .verticalScroll(rememberScrollState()),
                ) {
                    Text(logText, fontFamily = FontFamily.Monospace, fontSize = 11.sp)
                }
            },
            confirmButton = {
                TextButton(onClick = { showLogDialog = false }) { Text("Close") }
            },
            dismissButton = {
                Row {
                    TextButton(onClick = { logText = AppLogger.readTail(context) }) { Text("Refresh") }
                    TextButton(onClick = {
                        AppLogger.clear(context)
                        logText = AppLogger.readTail(context)
                    }) { Text("Clear") }
                }
            },
        )
    }

    if (showCodecsDialog) {
        AlertDialog(
            onDismissRequest = { showCodecsDialog = false },
            title = { Text("Device Media Encoders (${encodersList.size})") },
            text = {
                Column(
                    modifier = Modifier
                        .heightIn(max = 360.dp)
                        .verticalScroll(rememberScrollState()),
                    verticalArrangement = Arrangement.spacedBy(4.dp),
                ) {
                    encodersList.forEach { line ->
                        Text(line, fontFamily = FontFamily.Monospace, fontSize = 11.sp)
                    }
                }
            },
            confirmButton = {
                TextButton(onClick = { showCodecsDialog = false }) { Text("Close") }
            },
        )
    }
}
