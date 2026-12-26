package com.omnitool.studio.ui.screens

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
import androidx.compose.material3.Button
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalClipboardManager
import androidx.compose.ui.text.AnnotatedString
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import com.omnitool.studio.ui.components.MutedCaption
import com.omnitool.studio.ui.components.SectionCard
import java.util.Locale

@OptIn(ExperimentalLayoutApi::class)
@Composable
fun TextUtilsScreen() {
    val clipboard = LocalClipboardManager.current
    var text by remember { mutableStateOf("") }

    val words = if (text.isBlank()) 0 else text.trim().split(Regex("\\s+")).size
    val chars = text.length
    val lines = if (text.isEmpty()) 0 else text.lines().size

    Column(
        modifier = Modifier
            .fillMaxSize()
            .verticalScroll(rememberScrollState())
            .padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        SectionCard {
            Text("Text Editor & Analyzer", fontWeight = FontWeight.Bold)
            OutlinedTextField(
                value = text,
                onValueChange = { text = it },
                label = { Text("Type or paste text…") },
                modifier = Modifier
                    .fillMaxWidth()
                    .heightIn(min = 160.dp),
            )
            MutedCaption("Words: $words  •  Characters: $chars  •  Lines: $lines")
        }

        SectionCard {
            Text("Quick Transforms", fontWeight = FontWeight.Bold)
            FlowRow(
                horizontalArrangement = Arrangement.spacedBy(8.dp),
                verticalArrangement = Arrangement.spacedBy(8.dp),
            ) {
                OutlinedButton(onClick = { text = text.uppercase(Locale.getDefault()) }) {
                    Text("UPPERCASE")
                }
                OutlinedButton(onClick = { text = text.lowercase(Locale.getDefault()) }) {
                    Text("lowercase")
                }
                OutlinedButton(onClick = {
                    text = text.lowercase(Locale.getDefault())
                        .split(Regex("(\\s+)"))
                        .joinToString("") { token ->
                            if (token.isNotBlank()) token.replaceFirstChar { it.titlecase(Locale.getDefault()) } else token
                        }
                }) {
                    Text("Title Case")
                }
                OutlinedButton(onClick = {
                    text = text.lines().joinToString("\n") { it.trim() }.trim()
                }) {
                    Text("Trim Spaces")
                }
                OutlinedButton(onClick = {
                    text = text.lines().filter { it.isNotBlank() }.joinToString("\n")
                }) {
                    Text("Remove Blanks")
                }
                OutlinedButton(onClick = {
                    text = text.lines().distinct().joinToString("\n")
                }) {
                    Text("Deduplicate")
                }
                OutlinedButton(onClick = {
                    text = text.lines().sorted().joinToString("\n")
                }) {
                    Text("Sort Lines")
                }
            }
        }

        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.spacedBy(8.dp),
        ) {
            Button(
                onClick = { clipboard.setText(AnnotatedString(text)) },
                enabled = text.isNotEmpty(),
                modifier = Modifier.weight(1f),
            ) {
                Text("Copy Result")
            }
            OutlinedButton(
                onClick = { text = "" },
                enabled = text.isNotEmpty(),
                modifier = Modifier.weight(1f),
            ) {
                Text("Clear")
            }
        }
    }
}
