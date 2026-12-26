package com.omnitool.studio.ui.screens

import android.content.Intent
import android.net.Uri
import android.os.Build
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import com.omnitool.studio.data.AppDatabase
import com.omnitool.studio.data.HistoryEntry
import com.omnitool.studio.data.ProcessingQueue
import com.omnitool.studio.data.QueueStatus
import com.omnitool.studio.ui.components.MutedCaption
import com.omnitool.studio.ui.components.SectionCard
import com.omnitool.studio.ui.components.StatusBanner
import com.omnitool.studio.util.FileUtils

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

@Composable
fun SettingsScreen(
    darkTheme: Boolean,
    onToggleTheme: (Boolean) -> Unit,
) {
    val context = LocalContext.current
    var statusMsg by remember { mutableStateOf<String?>(null) }

    Column(
        modifier = Modifier
            .fillMaxSize()
            .verticalScroll(rememberScrollState())
            .padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        SectionCard {
            Text("Appearance", fontWeight = FontWeight.Bold)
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
        }

        SectionCard {
            Text("Device & Storage", fontWeight = FontWeight.Bold)
            MutedCaption("Device: ${Build.MANUFACTURER} ${Build.MODEL}")
            MutedCaption("Android: ${Build.VERSION.RELEASE} (API ${Build.VERSION.SDK_INT})")
            MutedCaption("Outputs saved to: Downloads/OmniTool-Output & Pictures/OmniTool-Output")
            OutlinedButton(onClick = {
                AppDatabase.get(context).clearHistory()
                statusMsg = "Processing history cleared."
            }) { Text("Clear Processing History") }
        }

        SectionCard {
            Text("About OmniTool Studio", fontWeight = FontWeight.Bold)
            MutedCaption("Version: 1.6.0 • 100% Offline (Zero INTERNET permission)")
            MutedCaption("Developer: Cyrus Hackman")
            MutedCaption("Email: cyrusapenteng11@gmail.com")
            MutedCaption("License: MIT License")
            Row(modifier = Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                Button(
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

        statusMsg?.let { StatusBanner(it, isError = false) }
    }
}
