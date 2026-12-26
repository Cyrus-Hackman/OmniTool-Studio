package com.omnitool.studio.util

import android.graphics.Bitmap
import java.io.ByteArrayOutputStream
import java.io.OutputStream

/**
 * Compact pure-Kotlin animated GIF89a encoder (3-3-2 web palette, zero external deps).
 * Used by the offline Video -> GIF tool.
 */
class SimpleGifEncoder(private val output: OutputStream) {
    private var started = false
    private var width = 0
    private var height = 0

    // Fixed 256-color 3-3-2 uniform palette for fast offline quantization
    private val palette = ByteArray(256 * 3).also { p ->
        for (i in 0 until 256) {
            val r = ((i shr 5) and 0x07) * 255 / 7
            val g = ((i shr 2) and 0x07) * 255 / 7
            val b = (i and 0x03) * 255 / 3
            p[i * 3] = r.toByte()
            p[i * 3 + 1] = g.toByte()
            p[i * 3 + 2] = b.toByte()
        }
    }

    fun start(w: Int, h: Int) {
        width = w
        height = h
        started = true
        // Header
        output.write("GIF89a".toByteArray(Charsets.US_ASCII))
        // Logical Screen Descriptor
        writeShort(w)
        writeShort(h)
        output.write(0xF7) // GCT flag=1, color res=7, sort=0, size=7 (256 colors)
        output.write(0)    // background color index
        output.write(0)    // pixel aspect ratio
        // Global Color Table
        output.write(palette)
        // Netscape Application Extension for infinite looping
        output.write(byteArrayOf(0x21, 0xFF.toByte(), 0x0B))
        output.write("NETSCAPE2.0".toByteArray(Charsets.US_ASCII))
        output.write(byteArrayOf(0x03, 0x01, 0x00, 0x00, 0x00))
    }

    fun addFrame(bitmap: Bitmap, delayCs: Int) {
        if (!started) start(bitmap.width, bitmap.height)
        val scaled = if (bitmap.width != width || bitmap.height != height) {
            Bitmap.createScaledBitmap(bitmap, width, height, true)
        } else {
            bitmap
        }

        // Graphic Control Extension
        output.write(byteArrayOf(0x21, 0xF9.toByte(), 0x04, 0x04))
        writeShort(delayCs.coerceAtLeast(2))
        output.write(0) // transparent color index
        output.write(0) // terminator

        // Image Descriptor
        output.write(0x2C)
        writeShort(0)
        writeShort(0)
        writeShort(width)
        writeShort(height)
        output.write(0) // no local color table

        // Quantize pixels to 3-3-2 palette indices
        val pixels = IntArray(width * height)
        scaled.getPixels(pixels, 0, width, 0, 0, width, height)
        val indices = ByteArray(pixels.size)
        for (i in pixels.indices) {
            val c = pixels[i]
            val r = ((c shr 16) and 0xFF) shr 5
            val g = ((c shr 8) and 0xFF) shr 5
            val b = (c and 0xFF) shr 6
            indices[i] = ((r shl 5) or (g shl 2) or b).toByte()
        }
        if (scaled != bitmap) scaled.recycle()

        // LZW encode (minimum code size = 8)
        output.write(8)
        val lzwBytes = lzwEncode(indices, 8)
        var offset = 0
        while (offset < lzwBytes.size) {
            val chunk = minOf(255, lzwBytes.size - offset)
            output.write(chunk)
            output.write(lzwBytes, offset, chunk)
            offset += chunk
        }
        output.write(0) // block terminator
    }

    fun finish() {
        if (started) {
            output.write(0x3B) // GIF trailer
            output.flush()
            started = false
        }
    }

    private fun writeShort(v: Int) {
        output.write(v and 0xFF)
        output.write((v shr 8) and 0xFF)
    }

    private fun lzwEncode(data: ByteArray, minCodeSize: Int): ByteArray {
        val clearCode = 1 shl minCodeSize
        val eoiCode = clearCode + 1
        var codeSize = minCodeSize + 1
        var nextCode = eoiCode + 1
        val maxTable = 4096

        val out = ByteArrayOutputStream()
        var bitBuf = 0
        var bitCount = 0

        fun emit(code: Int) {
            bitBuf = bitBuf or (code shl bitCount)
            bitCount += codeSize
            while (bitCount >= 8) {
                out.write(bitBuf and 0xFF)
                bitBuf = bitBuf ushr 8
                bitCount -= 8
            }
        }

        val dict = HashMap<Int, Int>(4096)
        emit(clearCode)
        if (data.isEmpty()) {
            emit(eoiCode)
            if (bitCount > 0) out.write(bitBuf and 0xFF)
            return out.toByteArray()
        }

        var prefix = data[0].toInt() and 0xFF
        for (i in 1 until data.size) {
            val k = data[i].toInt() and 0xFF
            val key = (prefix shl 8) or k
            val found = dict[key]
            if (found != null) {
                prefix = found
            } else {
                emit(prefix)
                if (nextCode < maxTable) {
                    dict[key] = nextCode
                    if (nextCode == (1 shl codeSize) && codeSize < 12) {
                        codeSize++
                    }
                    nextCode++
                } else {
                    emit(clearCode)
                    dict.clear()
                    codeSize = minCodeSize + 1
                    nextCode = eoiCode + 1
                }
                prefix = k
            }
        }
        emit(prefix)
        emit(eoiCode)
        if (bitCount > 0) out.write(bitBuf and 0xFF)
        return out.toByteArray()
    }
}
