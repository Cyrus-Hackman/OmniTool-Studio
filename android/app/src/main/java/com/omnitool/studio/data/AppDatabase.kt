package com.omnitool.studio.data

import android.content.ContentValues
import android.content.Context
import android.database.sqlite.SQLiteDatabase
import android.database.sqlite.SQLiteOpenHelper
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

data class HistoryEntry(
    val id: Long,
    val timestamp: String,
    val tool: String,
    val inputName: String,
    val outputName: String,
    val status: String,
    val details: String,
)

class AppDatabase private constructor(context: Context) :
    SQLiteOpenHelper(context.applicationContext, "omnitool_studio.db", null, 1) {

    override fun onCreate(db: SQLiteDatabase) {
        db.execSQL(
            """
            CREATE TABLE IF NOT EXISTS settings (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            )
            """.trimIndent()
        )
        db.execSQL(
            """
            CREATE TABLE IF NOT EXISTS history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp TEXT NOT NULL,
                tool TEXT NOT NULL,
                input_name TEXT,
                output_name TEXT,
                status TEXT NOT NULL,
                details TEXT
            )
            """.trimIndent()
        )
    }

    override fun onUpgrade(db: SQLiteDatabase, oldVersion: Int, newVersion: Int) = Unit

    fun getSetting(key: String, default: String = ""): String {
        readableDatabase.rawQuery("SELECT value FROM settings WHERE key = ?", arrayOf(key)).use { c ->
            return if (c.moveToFirst()) c.getString(0) else default
        }
    }

    fun setSetting(key: String, value: String) {
        val cv = ContentValues().apply {
            put("key", key)
            put("value", value)
        }
        writableDatabase.insertWithOnConflict("settings", null, cv, SQLiteDatabase.CONFLICT_REPLACE)
    }

    fun getBool(key: String, default: Boolean): Boolean {
        val v = getSetting(key, "")
        return if (v.isEmpty()) default else v.equals("true", ignoreCase = true) || v == "1"
    }

    fun addHistory(
        tool: String,
        inputName: String,
        outputName: String,
        status: String,
        details: String,
    ) {
        val ts = SimpleDateFormat("yyyy-MM-dd HH:mm:ss", Locale.US).format(Date())
        val cv = ContentValues().apply {
            put("timestamp", ts)
            put("tool", tool)
            put("input_name", inputName)
            put("output_name", outputName)
            put("status", status)
            put("details", details.take(500))
        }
        writableDatabase.insert("history", null, cv)
    }

    fun getHistory(limit: Int = 200): List<HistoryEntry> {
        val list = mutableListOf<HistoryEntry>()
        readableDatabase.rawQuery(
            "SELECT id, timestamp, tool, input_name, output_name, status, details FROM history ORDER BY id DESC LIMIT ?",
            arrayOf(limit.toString())
        ).use { c ->
            while (c.moveToNext()) {
                list.add(
                    HistoryEntry(
                        id = c.getLong(0),
                        timestamp = c.getString(1) ?: "",
                        tool = c.getString(2) ?: "",
                        inputName = c.getString(3) ?: "",
                        outputName = c.getString(4) ?: "",
                        status = c.getString(5) ?: "",
                        details = c.getString(6) ?: "",
                    )
                )
            }
        }
        return list
    }

    fun clearHistory() {
        writableDatabase.delete("history", null, null)
    }

    fun historyCount(): Int {
        readableDatabase.rawQuery("SELECT COUNT(*) FROM history", null).use { c ->
            return if (c.moveToFirst()) c.getInt(0) else 0
        }
    }

    fun completedCount(): Int {
        readableDatabase.rawQuery(
            "SELECT COUNT(*) FROM history WHERE status = 'Completed'",
            null
        ).use { c ->
            return if (c.moveToFirst()) c.getInt(0) else 0
        }
    }

    companion object {
        @Volatile
        private var instance: AppDatabase? = null

        fun get(context: Context): AppDatabase =
            instance ?: synchronized(this) {
                instance ?: AppDatabase(context).also { instance = it }
            }
    }
}
