package com.omnitool.studio.util

import android.util.Xml
import org.xmlpull.v1.XmlPullParser
import java.io.ByteArrayInputStream
import java.io.File
import java.io.FileOutputStream
import java.util.zip.ZipEntry
import java.util.zip.ZipInputStream
import java.util.zip.ZipOutputStream

/**
 * Pure-Kotlin OOXML reader & writer for .docx, .xlsx, and .pptx (no LibreOffice binary needed).
 */
object OfficeDocEngine {

    private fun readZipEntries(bytes: ByteArray): Map<String, ByteArray> {
        val map = linkedMapOf<String, ByteArray>()
        ZipInputStream(ByteArrayInputStream(bytes)).use { zis ->
            while (true) {
                val entry = zis.nextEntry ?: break
                if (!entry.isDirectory) {
                    map[entry.name] = zis.readBytes()
                }
                zis.closeEntry()
            }
        }
        return map
    }

    private fun escapeXml(s: String): String =
        s.replace("&", "&amp;")
            .replace("<", "&lt;")
            .replace(">", "&gt;")
            .replace("\"", "&quot;")
            .replace("'", "&apos;")

    /** Extract plain text paragraphs from a .docx file. */
    fun extractDocxText(bytes: ByteArray): String {
        val entries = readZipEntries(bytes)
        val docXml = entries["word/document.xml"] ?: error("Invalid .docx: missing word/document.xml")
        val parser = Xml.newPullParser()
        parser.setInput(ByteArrayInputStream(docXml), "UTF-8")
        val out = StringBuilder()
        var inText = false
        var event = parser.eventType
        while (event != XmlPullParser.END_DOCUMENT) {
            when (event) {
                XmlPullParser.START_TAG -> when (parser.name) {
                    "t" -> inText = true
                    "tab" -> out.append("\t")
                    "br" -> out.append("\n")
                }
                XmlPullParser.TEXT -> if (inText) out.append(parser.text)
                XmlPullParser.END_TAG -> when (parser.name) {
                    "t" -> inText = false
                    "p" -> out.append("\n")
                }
            }
            event = parser.next()
        }
        return out.toString().trimEnd()
    }

    /** Extract sheet rows (CSV-style) from an .xlsx workbook. */
    fun extractXlsxText(bytes: ByteArray): String {
        val entries = readZipEntries(bytes)
        val sharedStrings = mutableListOf<String>()
        entries["xl/sharedStrings.xml"]?.let { ssXml ->
            val p = Xml.newPullParser()
            p.setInput(ByteArrayInputStream(ssXml), "UTF-8")
            var inT = false
            val cur = StringBuilder()
            var ev = p.eventType
            while (ev != XmlPullParser.END_DOCUMENT) {
                when (ev) {
                    XmlPullParser.START_TAG -> if (p.name == "t") inT = true
                    XmlPullParser.TEXT -> if (inT) cur.append(p.text)
                    XmlPullParser.END_TAG -> {
                        if (p.name == "t") inT = false
                        if (p.name == "si") {
                            sharedStrings.add(cur.toString())
                            cur.clear()
                        }
                    }
                }
                ev = p.next()
            }
        }

        val sheetKeys = entries.keys
            .filter { it.matches(Regex("xl/worksheets/sheet\\d+\\.xml")) }
            .sortedBy { Regex("\\d+").find(it)?.value?.toIntOrNull() ?: 0 }
        if (sheetKeys.isEmpty()) error("Invalid .xlsx: no worksheets found.")

        val out = StringBuilder()
        sheetKeys.forEachIndexed { idx, key ->
            if (sheetKeys.size > 1) out.appendLine("--- Sheet ${idx + 1} ---")
            val p = Xml.newPullParser()
            p.setInput(ByteArrayInputStream(entries[key]!!), "UTF-8")
            var cellType = ""
            var inV = false
            val rowCells = mutableListOf<String>()
            val cellVal = StringBuilder()
            var ev = p.eventType
            while (ev != XmlPullParser.END_DOCUMENT) {
                when (ev) {
                    XmlPullParser.START_TAG -> when (p.name) {
                        "c" -> {
                            cellType = p.getAttributeValue(null, "t") ?: ""
                            cellVal.clear()
                        }
                        "v", "t" -> inV = true
                        "row" -> rowCells.clear()
                    }
                    XmlPullParser.TEXT -> if (inV) cellVal.append(p.text)
                    XmlPullParser.END_TAG -> when (p.name) {
                        "v", "t" -> inV = false
                        "c" -> {
                            val raw = cellVal.toString()
                            val decoded = if (cellType == "s") {
                                raw.toIntOrNull()?.let { sharedStrings.getOrNull(it) } ?: raw
                            } else raw
                            rowCells.add(decoded)
                        }
                        "row" -> if (rowCells.isNotEmpty()) out.appendLine(rowCells.joinToString("\t"))
                    }
                }
                ev = p.next()
            }
            out.appendLine()
        }
        return out.toString().trimEnd()
    }

    /** Extract slide text from a .pptx presentation. */
    fun extractPptxText(bytes: ByteArray): String {
        val entries = readZipEntries(bytes)
        val slideKeys = entries.keys
            .filter { it.matches(Regex("ppt/slides/slide\\d+\\.xml")) }
            .sortedBy { Regex("\\d+").find(it)?.value?.toIntOrNull() ?: 0 }
        if (slideKeys.isEmpty()) error("Invalid .pptx: no slides found.")

        val out = StringBuilder()
        slideKeys.forEachIndexed { idx, key ->
            out.appendLine("--- Slide ${idx + 1} ---")
            val p = Xml.newPullParser()
            p.setInput(ByteArrayInputStream(entries[key]!!), "UTF-8")
            var inT = false
            var ev = p.eventType
            while (ev != XmlPullParser.END_DOCUMENT) {
                when (ev) {
                    XmlPullParser.START_TAG -> if (p.name == "t") inT = true
                    XmlPullParser.TEXT -> if (inT) out.append(p.text)
                    XmlPullParser.END_TAG -> {
                        if (p.name == "t") inT = false
                        if (p.name == "p") out.appendLine()
                    }
                }
                ev = p.next()
            }
            out.appendLine()
        }
        return out.toString().trimEnd()
    }

    /** Write plain text into a valid, Word/LibreOffice-compatible .docx file. */
    fun writeTextToDocx(text: String, dest: File) {
        val contentTypes = """
            <?xml version="1.0" encoding="UTF-8" standalone="yes"?>
            <Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
              <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
              <Default Extension="xml" ContentType="application/xml"/>
              <Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>
            </Types>
        """.trimIndent()

        val rootRels = """
            <?xml version="1.0" encoding="UTF-8" standalone="yes"?>
            <Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
              <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>
            </Relationships>
        """.trimIndent()

        val docRels = """
            <?xml version="1.0" encoding="UTF-8" standalone="yes"?>
            <Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"/>
        """.trimIndent()

        val paragraphs = text.replace("\r\n", "\n").replace("\r", "\n").split("\n").joinToString("") { line ->
            val safe = escapeXml(line)
            """<w:p><w:r><w:t xml:space="preserve">$safe</w:t></w:r></w:p>"""
        }

        val docXml = """
            <?xml version="1.0" encoding="UTF-8" standalone="yes"?>
            <w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
              <w:body>
                $paragraphs
                <w:sectPr/>
              </w:body>
            </w:document>
        """.trimIndent()

        ZipOutputStream(FileOutputStream(dest)).use { zos ->
            fun put(name: String, xml: String) {
                zos.putNextEntry(ZipEntry(name))
                zos.write(xml.toByteArray(Charsets.UTF_8))
                zos.closeEntry()
            }
            put("[Content_Types].xml", contentTypes)
            put("_rels/.rels", rootRels)
            put("word/_rels/document.xml.rels", docRels)
            put("word/document.xml", docXml)
        }
    }

    /** Extract text from OpenDocument files (.odt, .ods, .odp) by parsing content.xml. */
    fun extractOdfText(bytes: ByteArray): String {
        val entries = readZipEntries(bytes)
        val contentXml = entries["content.xml"] ?: error("Invalid OpenDocument file: missing content.xml")
        val parser = Xml.newPullParser()
        parser.setInput(ByteArrayInputStream(contentXml), "UTF-8")
        val out = StringBuilder()
        var inText = false
        var ev = parser.eventType
        while (ev != XmlPullParser.END_DOCUMENT) {
            when (ev) {
                XmlPullParser.START_TAG -> when (parser.name) {
                    "p", "h" -> inText = true
                    "tab" -> if (inText) out.append("\t")
                    "line-break" -> if (inText) out.append("\n")
                }
                XmlPullParser.TEXT -> if (inText) out.append(parser.text)
                XmlPullParser.END_TAG -> when (parser.name) {
                    "p", "h" -> {
                        inText = false
                        out.append("\n")
                    }
                    "table-cell" -> out.append("\t")
                    "table-row" -> out.append("\n")
                }
            }
            ev = parser.next()
        }
        return out.toString().trimEnd()
    }

    /** Extract readable plain text from an RTF document (pure-Kotlin control-word stripper). */
    fun extractRtfText(bytes: ByteArray): String {
        val raw = bytes.toString(Charsets.ISO_8859_1)
        val cleaned = raw
            .replace(Regex("\\{\\\\\\*[^{}]*\\}"), "")
            .replace(Regex("\\\\par[d]?\\b ?"), "\n")
            .replace(Regex("\\\\tab\\b ?"), "\t")
            .replace(Regex("\\\\'([0-9a-fA-F]{2})")) { m ->
                m.groupValues[1].toInt(16).toChar().toString()
            }
            .replace(Regex("\\\\[a-zA-Z]+-?\\d* ?"), "")
            .replace("{", "")
            .replace("}", "")
            .replace("\\", "")
        return cleaned.lines().joinToString("\n") { it.trimEnd() }.trim()
    }
}
