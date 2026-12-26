package com.omnitool.studio

import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.BackHandler
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.padding
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.material3.TopAppBar
import androidx.compose.material3.TopAppBarDefaults
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import com.omnitool.studio.ui.screens.ArchiveToolScreen
import com.omnitool.studio.ui.screens.ChecksumScreen
import com.omnitool.studio.ui.screens.HomeScreen
import com.omnitool.studio.ui.screens.ImageToolScreen
import com.omnitool.studio.ui.screens.PdfToolScreen
import com.omnitool.studio.ui.screens.QrScreen
import com.omnitool.studio.ui.screens.TextUtilsScreen
import com.omnitool.studio.ui.theme.OmniToolTheme
import com.omnitool.studio.ui.theme.Slate100
import com.omnitool.studio.ui.theme.Slate900

enum class OmniScreen(val title: String) {
    HOME("OmniTool Studio"),
    IMAGE("Image Compressor"),
    PDF("PDF Tools"),
    ARCHIVE("ZIP Compressor"),
    CHECKSUM("Checksums"),
    QR("QR Generator"),
    TEXT("Text Utilities"),
}

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()
        setContent {
            OmniToolTheme {
                OmniToolApp()
            }
        }
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun OmniToolApp() {
    var current by rememberSaveable { mutableStateOf(OmniScreen.HOME) }

    BackHandler(enabled = current != OmniScreen.HOME) {
        current = OmniScreen.HOME
    }

    Scaffold(
        modifier = Modifier.fillMaxSize(),
        containerColor = Slate900,
        topBar = {
            TopAppBar(
                title = {
                    Text(
                        text = current.title,
                        fontWeight = FontWeight.Bold,
                        color = Slate100,
                    )
                },
                navigationIcon = {
                    if (current != OmniScreen.HOME) {
                        IconButton(onClick = { current = OmniScreen.HOME }) {
                            Icon(
                                imageVector = Icons.AutoMirrored.Filled.ArrowBack,
                                contentDescription = "Back",
                                tint = Slate100,
                            )
                        }
                    }
                },
                colors = TopAppBarDefaults.topAppBarColors(
                    containerColor = Slate900,
                    titleContentColor = Slate100,
                ),
            )
        },
    ) { innerPadding ->
        Box(
            modifier = Modifier
                .fillMaxSize()
                .padding(innerPadding)
        ) {
            when (current) {
                OmniScreen.HOME -> HomeScreen(onOpenScreen = { current = it })
                OmniScreen.IMAGE -> ImageToolScreen()
                OmniScreen.PDF -> PdfToolScreen()
                OmniScreen.ARCHIVE -> ArchiveToolScreen()
                OmniScreen.CHECKSUM -> ChecksumScreen()
                OmniScreen.QR -> QrScreen()
                OmniScreen.TEXT -> TextUtilsScreen()
            }
        }
    }
}
