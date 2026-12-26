package com.omnitool.studio.data

import android.content.Context
import com.omnitool.studio.util.AppLogger
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import java.io.File
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale
import java.util.UUID

enum class QueueStatus(val label: String) {
    QUEUED("Queued"),
    RUNNING("Running"),
    COMPLETED("Completed"),
    FAILED("Failed"),
    CANCELLED("Cancelled"),
}

data class QueueTask(
    val id: String,
    val title: String,
    val toolName: String,
    val inputName: String,
    val status: QueueStatus = QueueStatus.QUEUED,
    val progress: Float = 0f,
    val details: String = "",
    val outputFile: File? = null,
    val mimeType: String = "application/octet-stream",
    val createdAt: String = SimpleDateFormat("HH:mm:ss", Locale.US).format(Date()),
)

object ProcessingQueue {
    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.IO)
    private val runningJobs = mutableMapOf<String, Job>()

    private val _tasks = MutableStateFlow<List<QueueTask>>(emptyList())
    val tasks: StateFlow<List<QueueTask>> = _tasks.asStateFlow()

    fun enqueue(
        context: Context,
        title: String,
        toolName: String,
        inputName: String,
        mimeType: String = "application/octet-stream",
        block: suspend (onProgress: (Float) -> Unit) -> Pair<String, File?>,
    ): String {
        val id = UUID.randomUUID().toString().take(8)
        val appCtx = context.applicationContext
        val task = QueueTask(
            id = id,
            title = title,
            toolName = toolName,
            inputName = inputName,
            mimeType = mimeType,
        )
        _tasks.update { listOf(task) + it }

        val job = scope.launch {
            AppLogger.info(appCtx, "Queue", "Started [$toolName] $title")
            updateTask(id) { it.copy(status = QueueStatus.RUNNING, progress = 0.05f) }
            try {
                val (summary, outFile) = block { pct ->
                    updateTask(id) { it.copy(progress = pct.coerceIn(0f, 1f)) }
                }
                AppLogger.info(appCtx, "Queue", "Completed [$toolName] $title — $summary")
                updateTask(id) {
                    it.copy(
                        status = QueueStatus.COMPLETED,
                        progress = 1f,
                        details = summary,
                        outputFile = outFile,
                    )
                }
                AppDatabase.get(appCtx).addHistory(
                    tool = toolName,
                    inputName = inputName,
                    outputName = outFile?.name ?: "",
                    status = QueueStatus.COMPLETED.label,
                    details = summary,
                )
            } catch (_: CancellationException) {
                AppLogger.warn(appCtx, "Queue", "Cancelled [$toolName] $title")
                updateTask(id) { it.copy(status = QueueStatus.CANCELLED, details = "Cancelled by user") }
                AppDatabase.get(appCtx).addHistory(
                    tool = toolName,
                    inputName = inputName,
                    outputName = "",
                    status = QueueStatus.CANCELLED.label,
                    details = "Cancelled by user",
                )
            } catch (e: Exception) {
                val msg = e.message ?: "Unknown error"
                AppLogger.error(appCtx, "Queue", "Failed [$toolName] $title — $msg")
                updateTask(id) { it.copy(status = QueueStatus.FAILED, details = msg) }
                AppDatabase.get(appCtx).addHistory(
                    tool = toolName,
                    inputName = inputName,
                    outputName = "",
                    status = QueueStatus.FAILED.label,
                    details = msg,
                )
            } finally {
                runningJobs.remove(id)
            }
        }
        runningJobs[id] = job
        return id
    }

    fun cancel(id: String) {
        runningJobs[id]?.cancel()
    }

    fun clearFinished() {
        _tasks.update { list ->
            list.filter { it.status == QueueStatus.QUEUED || it.status == QueueStatus.RUNNING }
        }
    }

    private fun updateTask(id: String, transform: (QueueTask) -> QueueTask) {
        _tasks.update { list -> list.map { if (it.id == id) transform(it) else it } }
    }
}
