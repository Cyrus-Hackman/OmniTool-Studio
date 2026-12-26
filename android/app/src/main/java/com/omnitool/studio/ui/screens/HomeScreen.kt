package com.omnitool.studio.ui.screens

import android.os.Environment
import android.os.StatFs
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Audiotrack
import androidx.compose.material.icons.filled.Build
import androidx.compose.material.icons.filled.ElectricBolt
import androidx.compose.material.icons.filled.Folder
import androidx.compose.material.icons.filled.FolderZip
import androidx.compose.material.icons.filled.History
import androidx.compose.material.icons.filled.Image
import androidx.compose.material.icons.filled.PictureAsPdf
import androidx.compose.material.icons.filled.Queue
import androidx.compose.material.icons.filled.Settings
import androidx.compose.material.icons.filled.SwapHoriz
import androidx.compose.material.icons.filled.Videocam
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import com.omnitool.studio.OmniScreen
import com.omnitool.studio.data.AppDatabase
import com.omnitool.studio.ui.theme.Emerald500
import com.omnitool.studio.ui.theme.Indigo400
import com.omnitool.studio.ui.theme.Indigo500
import com.omnitool.studio.ui.theme.Slate400
import com.omnitool.studio.util.FileUtils

private data class ToolTile(
    val screen: OmniScreen,
    val title: String,
    val subtitle: String,
    val icon: ImageVector,
    val accent: Color,
)

@Composable
fun HomeScreen(onOpenScreen: (OmniScreen) -> Unit) {
    val context = LocalContext.current
    var completed by remember { mutableIntStateOf(0) }
    var totalHist by remember { mutableIntStateOf(0) }

    LaunchedEffect(Unit) {
        val db = AppDatabase.get(context)
        completed = db.completedCount()
        totalHist = db.historyCount()
    }

    val freeBytes = remember {
        try {
            val s = StatFs(Environment.getDataDirectory().path)
            s.availableBytes
        } catch (_: Exception) {
            0L
        }
    }

    val tools = listOf(
        ToolTile(OmniScreen.AUDIO, "Audio Tools", "Cut, extract, record & WAV DSP", Icons.Filled.Audiotrack, Color(0xFFEC4899)),
        ToolTile(OmniScreen.VIDEO, "Video Tools", "Trim, GIF, frame grab & sheet", Icons.Filled.Videocam, Color(0xFFF97316)),
        ToolTile(OmniScreen.IMAGE, "Image Tools", "Compress, crop, rotate & EXIF", Icons.Filled.Image, Color(0xFF38BDF8)),
        ToolTile(OmniScreen.ARCHIVE, "File Compressor", "ZIP, TAR.GZ & safe extract", Icons.Filled.FolderZip, Color(0xFFF59E0B)),
        ToolTile(OmniScreen.CONVERTER, "File Converter", "Bulk docs → PDF / HTML / TXT", Icons.Filled.SwapHoriz, Color(0xFF14B8A6)),
        ToolTile(OmniScreen.PDF, "PDF Tools", "Merge, split, rotate, OCR & info", Icons.Filled.PictureAsPdf, Color(0xFFF43F5E)),
        ToolTile(OmniScreen.FILE_MANAGER, "File Manager", "Browse folders & analyze sizes", Icons.Filled.Folder, Color(0xFFEAB308)),
        ToolTile(OmniScreen.UTILITIES, "Utilities", "Dupes, rename, split, QR, hash", Icons.Filled.Build, Color(0xFFA78BFA)),
        ToolTile(OmniScreen.QUEUE, "Queue", "Live jobs, progress & cancel", Icons.Filled.Queue, Indigo400),
        ToolTile(OmniScreen.HISTORY, "History", "SQLite processed file log", Icons.Filled.History, Color(0xFF22C55E)),
        ToolTile(OmniScreen.SETTINGS, "Settings", "Theme, storage & about", Icons.Filled.Settings, Slate400),
    )

    Column(
        modifier = Modifier
            .fillMaxSize()
            .verticalScroll(rememberScrollState())
            .padding(horizontal = 16.dp, vertical = 12.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        Card(
            modifier = Modifier.fillMaxWidth(),
            shape = RoundedCornerShape(18.dp),
            colors = CardDefaults.cardColors(containerColor = Indigo500.copy(alpha = 0.16f)),
            border = BorderStroke(1.dp, Indigo500.copy(alpha = 0.45f)),
        ) {
            Row(
                modifier = Modifier.padding(16.dp),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(12.dp),
            ) {
                Surface(shape = RoundedCornerShape(12.dp), color = Indigo500.copy(alpha = 0.25f)) {
                    Icon(
                        imageVector = Icons.Filled.ElectricBolt,
                        contentDescription = null,
                        tint = Indigo400,
                        modifier = Modifier.padding(10.dp).size(26.dp),
                    )
                }
                Column(verticalArrangement = Arrangement.spacedBy(2.dp)) {
                    Text("OmniTool Studio v1.6.0", style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.Bold)
                    Text("100% Offline • Zero INTERNET permission", style = MaterialTheme.typography.bodySmall, color = Emerald500)
                    Text("Processed: $completed/$totalHist • Free: ${FileUtils.formatBytes(freeBytes)}", style = MaterialTheme.typography.bodySmall, color = Slate400)
                }
            }
        }

        tools.chunked(2).forEach { pair ->
            Row(modifier = Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                pair.forEach { tile ->
                    ToolCard(tile = tile, modifier = Modifier.weight(1f), onClick = { onOpenScreen(tile.screen) })
                }
                if (pair.size == 1) Spacer(modifier = Modifier.weight(1f))
            }
        }

        Spacer(modifier = Modifier.height(6.dp))
        Text(
            text = "Built by Cyrus Hackman • MIT License",
            style = MaterialTheme.typography.bodySmall,
            color = Slate400,
            modifier = Modifier.align(Alignment.CenterHorizontally),
        )
        Spacer(modifier = Modifier.height(12.dp))
    }
}

@Composable
private fun ToolCard(tile: ToolTile, modifier: Modifier = Modifier, onClick: () -> Unit) {
    Card(
        modifier = modifier.clickable(onClick = onClick),
        shape = RoundedCornerShape(16.dp),
        colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surface),
        border = BorderStroke(1.dp, MaterialTheme.colorScheme.surfaceVariant),
    ) {
        Column(modifier = Modifier.padding(14.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
            Surface(shape = RoundedCornerShape(10.dp), color = tile.accent.copy(alpha = 0.16f)) {
                Icon(imageVector = tile.icon, contentDescription = tile.title, tint = tile.accent, modifier = Modifier.padding(8.dp).size(22.dp))
            }
            Text(tile.title, style = MaterialTheme.typography.titleSmall, fontWeight = FontWeight.Bold)
            Text(tile.subtitle, style = MaterialTheme.typography.bodySmall, color = Slate400, minLines = 2)
        }
    }
}
