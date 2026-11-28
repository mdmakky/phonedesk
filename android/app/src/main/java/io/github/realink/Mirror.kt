package io.github.realink

import java.nio.ByteBuffer

/** Screen video helpers, pure so they run in JVM tests. Packet layout matches realink/link/video.py. */
object Mirror {
    const val CONFIG = 1
    const val KEY = 2
    const val HEADER = 13

    /** 4-byte length (pts + flags + data), 8-byte presentation time in µs, 1-byte flags. */
    fun header(dataSize: Int, ptsUs: Long, flags: Int): ByteArray =
        ByteBuffer.allocate(HEADER).putInt(dataSize + 9).putLong(ptsUs).put(flags.toByte()).array()

    /** The screen fitted into max px on its long side, both sides a multiple of 16 for the encoder. */
    fun scaled(width: Int, height: Int, max: Int): Pair<Int, Int> {
        val scale = minOf(1.0, max.toDouble() / maxOf(width, height))
        fun fit(side: Int) = ((side * scale).toInt() / 16 * 16).coerceAtLeast(16)
        return fit(width) to fit(height)
    }

    /** A 0..1 fraction from the PC as a pixel on a screen side of size px. */
    fun pixel(fraction: Double, size: Int): Float = (fraction.coerceIn(0.0, 1.0) * (size - 1)).toFloat()
}
