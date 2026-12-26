package com.omnitool.studio.ui.screens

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
import androidx.compose.material.icons.filled.ElectricBolt
import androidx.compose.material.icons.filled.Fingerprint
import androidx.compose.material.icons.filled.FolderZip
import androidx.compose.material.icons.filled.Image
import androidx.compose.material.icons.filled.PictureAsPdf
import androidx.compose.material.icons.filled.QrCode2
import androidx.compose.material.icons.filled.TextFields
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import com.omnitool.studio.OmniScreen
import com.omnitool.studio.ui.theme.Emerald500
import com.omnitool.studio.ui.theme.Indigo400
import com.omnitool.studio.ui.theme.Indigo500
import com.omnitool.studio.ui.theme.Slate100
import com.omnitool.studio.ui.theme.Slate400
import com.omnitool.studio.ui.theme.Slate700
import com.omnitool.studio.ui.theme.Slate800

private data class ToolTile(
    val screen: OmniScreen,
    val title: String,
    val subtitle: String,
    val icon: ImageVector,
    val accent: Color,
)

@Composable
fun HomeScreen(onOpenScreen: (OmniScreen) -> Unit) {
    val tools = listOf(
        ToolTile(
            OmniScreen.IMAGE,
            "Image Compressor",
            "Resize & convert JPG, PNG, WEBP",
            Icons.Filled.Image,
            Color(0xFF38BDF8),
        ),
        ToolTile(
            OmniScreen.PDF,
            "PDF Tools",
            "Images to PDF, render & compress",
            Icons.Filled.PictureAsPdf,
            Color(0xFFF43F5E),
        ),
        ToolTile(
            OmniScreen.ARCHIVE,
            "ZIP Compressor",
            "Create & safely extract ZIP archives",
            Icons.Filled.FolderZip,
            Color(0xFFF59E0B),
        ),
        ToolTile(
            OmniScreen.CHECKSUM,
            "Checksums",
            "MD5, SHA-1, SHA-256, SHA-512 verify",
            Icons.Filled.Fingerprint,
            Color(0xFF22C55E),
        ),
        ToolTile(
            OmniScreen.QR,
            "QR Generator",
            "Create & share high-res QR PNGs",
            Icons.Filled.QrCode2,
            Indigo400,
        ),
        ToolTile(
            OmniScreen.TEXT,
            "Text Utilities",
            "Word count, case, clean & deduplicate",
            Icons.Filled.TextFields,
            Color(0xFFA78BFA),
        ),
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
                Surface(
                    shape = RoundedCornerShape(12.dp),
                    color = Indigo500.copy(alpha = 0.25f),
                ) {
                    Icon(
                        imageVector = Icons.Filled.ElectricBolt,
                        contentDescription = null,
                        tint = Indigo400,
                        modifier = Modifier
                            .padding(10.dp)
                            .size(26.dp),
                    )
                }
                Column(verticalArrangement = Arrangement.spacedBy(2.dp)) {
                    Text(
                        text = "100% Offline Mobile Companion",
                        style = MaterialTheme.typography.titleMedium,
                        fontWeight = FontWeight.Bold,
                        color = Slate100,
                    )
                    Text(
                        text = "Zero internet permission. All files stay on your phone.",
                        style = MaterialTheme.typography.bodySmall,
                        color = Emerald500,
                    )
                }
            }
        }

        tools.chunked(2).forEach { pair ->
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.spacedBy(12.dp),
            ) {
                pair.forEach { tile ->
                    ToolCard(
                        tile = tile,
                        modifier = Modifier.weight(1f),
                        onClick = { onOpenScreen(tile.screen) },
                    )
                }
                if (pair.size == 1) {
                    Spacer(modifier = Modifier.weight(1f))
                }
            }
        }

        Spacer(modifier = Modifier.height(6.dp))
        Text(
            text = "OmniTool Studio v1.5.0 • Built by Cyrus Hackman • MIT License",
            style = MaterialTheme.typography.bodySmall,
            color = Slate400,
            modifier = Modifier.align(Alignment.CenterHorizontally),
        )
        Spacer(modifier = Modifier.height(12.dp))
    }
}

@Composable
private fun ToolCard(
    tile: ToolTile,
    modifier: Modifier = Modifier,
    onClick: () -> Unit,
) {
    Card(
        modifier = modifier.clickable(onClick = onClick),
        shape = RoundedCornerShape(16.dp),
        colors = CardDefaults.cardColors(containerColor = Slate800),
        border = BorderStroke(1.dp, Slate700.copy(alpha = 0.65f)),
    ) {
        Column(
            modifier = Modifier.padding(16.dp),
            verticalArrangement = Arrangement.spacedBy(8.dp),
        ) {
            Surface(
                shape = RoundedCornerShape(10.dp),
                color = tile.accent.copy(alpha = 0.16f),
            ) {
                Icon(
                    imageVector = tile.icon,
                    contentDescription = tile.title,
                    tint = tile.accent,
                    modifier = Modifier
                        .padding(8.dp)
                        .size(24.dp),
                )
            }
            Text(
                text = tile.title,
                style = MaterialTheme.typography.titleSmall,
                fontWeight = FontWeight.Bold,
                color = Slate100,
            )
            Text(
                text = tile.subtitle,
                style = MaterialTheme.typography.bodySmall,
                color = Slate400,
                minLines = 2,
            )
        }
    }
}
