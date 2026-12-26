package com.omnitool.studio.ui.theme

import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.graphics.Color

val Slate950 = Color(0xFF0B1120)
val Slate900 = Color(0xFF0F172A)
val Slate800 = Color(0xFF1E293B)
val Slate700 = Color(0xFF334155)
val Slate400 = Color(0xFF94A3B8)
val Slate200 = Color(0xFFE2E8F0)
val Slate100 = Color(0xFFF1F5F9)
val Slate50 = Color(0xFFF8FAFC)

val Indigo500 = Color(0xFF6366F1)
val Indigo400 = Color(0xFF818CF8)
val Emerald500 = Color(0xFF22C55E)
val Amber500 = Color(0xFFF59E0B)
val Rose500 = Color(0xFFF43F5E)

private val OmniDarkColorScheme = darkColorScheme(
    primary = Indigo500,
    onPrimary = Color.White,
    secondary = Indigo400,
    onSecondary = Slate950,
    background = Slate900,
    onBackground = Slate100,
    surface = Slate800,
    onSurface = Slate100,
    surfaceVariant = Slate700,
    onSurfaceVariant = Slate400,
    error = Rose500,
    onError = Color.White,
)

private val OmniLightColorScheme = lightColorScheme(
    primary = Indigo500,
    onPrimary = Color.White,
    secondary = Indigo400,
    onSecondary = Color.White,
    background = Slate50,
    onBackground = Slate900,
    surface = Color.White,
    onSurface = Slate900,
    surfaceVariant = Slate200,
    onSurfaceVariant = Slate700,
    error = Rose500,
    onError = Color.White,
)

@Composable
fun OmniToolTheme(
    darkTheme: Boolean = true,
    content: @Composable () -> Unit,
) {
    MaterialTheme(
        colorScheme = if (darkTheme) OmniDarkColorScheme else OmniLightColorScheme,
        content = content,
    )
}
