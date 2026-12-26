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
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.material3.TopAppBar
import androidx.compose.material3.TopAppBarDefaults
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import com.omnitool.studio.data.AppDatabase
import com.omnitool.studio.ui.screens.ArchiveToolScreen
import com.omnitool.studio.ui.screens.AudioToolScreen
import com.omnitool.studio.ui.screens.ChecksumScreen
import com.omnitool.studio.ui.screens.ConverterScreen
import com.omnitool.studio.ui.screens.FileManagerScreen
import com.omnitool.studio.ui.screens.HistoryScreen
import com.omnitool.studio.ui.screens.HomeScreen
import com.omnitool.studio.ui.screens.ImageToolScreen
import com.omnitool.studio.ui.screens.PdfToolScreen
import com.omnitool.studio.ui.screens.QrScreen
import com.omnitool.studio.ui.screens.QueueScreen
import com.omnitool.studio.ui.screens.SettingsScreen
import com.omnitool.studio.ui.screens.TextUtilsScreen
import com.omnitool.studio.ui.screens.UtilitiesScreen
import com.omnitool.studio.ui.screens.VideoToolScreen
import com.omnitool.studio.ui.theme.OmniToolTheme
import com.omnitool.studio.util.AppLogger

enum class OmniScreen(val title: String) {
    HOME("OmniTool Studio"),
    AUDIO("Audio Tools"),
    VIDEO("Video Tools"),
    IMAGE("Image Tools"),
    ARCHIVE("File Compressor"),
    CONVERTER("File Converter"),
    PDF("PDF & Document Tools"),
    FILE_MANAGER("File Manager"),
    UTILITIES("Utilities"),
    QUEUE("Processing Queue"),
    HISTORY("History"),
    SETTINGS("Settings"),
    CHECKSUM("Checksums"),
    QR("QR Generator"),
    TEXT("Text Utilities"),
}

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        AppLogger.info(this, "App", "OmniTool Studio Android 1.7.0 started")
        enableEdgeToEdge()
        setContent {
            val context = LocalContext.current
            var darkTheme by remember {
                mutableStateOf(AppDatabase.get(context).getBool("dark_theme", true))
            }
            OmniToolTheme(darkTheme = darkTheme) {
                OmniToolApp(
                    darkTheme = darkTheme,
                    onToggleTheme = { enabled ->
                        darkTheme = enabled
                        AppDatabase.get(context).setSetting("dark_theme", enabled.toString())
                    },
                )
            }
        }
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun OmniToolApp(
    darkTheme: Boolean,
    onToggleTheme: (Boolean) -> Unit,
) {
    val context = LocalContext.current
    var current by rememberSaveable {
        val saved = AppDatabase.get(context).getSetting("startup_page", OmniScreen.HOME.name)
        val initial = OmniScreen.entries.firstOrNull { it.name == saved } ?: OmniScreen.HOME
        mutableStateOf(initial)
    }

    BackHandler(enabled = current != OmniScreen.HOME) {
        current = when (current) {
            OmniScreen.CHECKSUM, OmniScreen.QR, OmniScreen.TEXT -> OmniScreen.UTILITIES
            else -> OmniScreen.HOME
        }
    }

    Scaffold(
        modifier = Modifier.fillMaxSize(),
        containerColor = MaterialTheme.colorScheme.background,
        topBar = {
            TopAppBar(
                title = {
                    Text(
                        text = current.title,
                        fontWeight = FontWeight.Bold,
                    )
                },
                navigationIcon = {
                    if (current != OmniScreen.HOME) {
                        IconButton(onClick = {
                            current = when (current) {
                                OmniScreen.CHECKSUM, OmniScreen.QR, OmniScreen.TEXT -> OmniScreen.UTILITIES
                                else -> OmniScreen.HOME
                            }
                        }) {
                            Icon(
                                imageVector = Icons.AutoMirrored.Filled.ArrowBack,
                                contentDescription = "Back",
                            )
                        }
                    }
                },
                colors = TopAppBarDefaults.topAppBarColors(
                    containerColor = MaterialTheme.colorScheme.background,
                    titleContentColor = MaterialTheme.colorScheme.onBackground,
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
                OmniScreen.AUDIO -> AudioToolScreen()
                OmniScreen.VIDEO -> VideoToolScreen()
                OmniScreen.IMAGE -> ImageToolScreen()
                OmniScreen.ARCHIVE -> ArchiveToolScreen()
                OmniScreen.CONVERTER -> ConverterScreen(onOpenScreen = { current = it })
                OmniScreen.PDF -> PdfToolScreen()
                OmniScreen.FILE_MANAGER -> FileManagerScreen()
                OmniScreen.UTILITIES -> UtilitiesScreen(onOpenScreen = { current = it })
                OmniScreen.QUEUE -> QueueScreen()
                OmniScreen.HISTORY -> HistoryScreen()
                OmniScreen.SETTINGS -> SettingsScreen(darkTheme = darkTheme, onToggleTheme = onToggleTheme)
                OmniScreen.CHECKSUM -> ChecksumScreen()
                OmniScreen.QR -> QrScreen()
                OmniScreen.TEXT -> TextUtilsScreen()
            }
        }
    }
}
