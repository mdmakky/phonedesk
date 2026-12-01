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

    /** While catching up after a slow network, only codec config and key frames go out; a delta frame
     *  without the frames before it would show as smeared blocks on the PC. */
    fun keep(flags: Int, dropping: Boolean) = !dropping || flags and (CONFIG or KEY) != 0

    /** Frames sent but not yet acknowledged by the PC; both counters wrap at 32 bits. */
    fun inFlight(sent: Int, acked: Int) = sent - acked

    /** The camera size for a webcam: the largest 16:9 one that fits max on its long side, else the largest that fits. */
    fun cameraSize(sizes: List<Pair<Int, Int>>, max: Int): Pair<Int, Int>? {
        val fits = sizes.filter { (w, h) -> maxOf(w, h) <= max && w % 2 == 0 && h % 2 == 0 }
        val wide = fits.filter { (w, h) -> w * 9 == h * 16 }
        return (wide.ifEmpty { fits }).maxByOrNull { (w, h) -> w * h }
    }

    /** A 0..1 fraction from the PC as a pixel on a screen side of size px. */
    fun pixel(fraction: Double, size: Int): Float = (fraction.coerceIn(0.0, 1.0) * (size - 1)).toFloat()
}

/** Video bitrate that follows the Wi-Fi: down 30 % when frames pile up (at most twice a second),
 *  up 15 % after two clean seconds, between 0.8 Mbps and the target. Pure, so it runs in JVM tests. */
class Bitrate(private val target: Int, private val floor: Int = 800_000) {
    var current = target
        private set
    private var changed = 0L

    fun lower(now: Long): Int? {
        if (now - changed < 500 || current <= floor) return null
        current = maxOf(floor, (current * 0.7).toInt()); changed = now
        return current
    }

    fun raise(now: Long): Int? {
        if (now - changed < 2000 || current >= target) return null
        current = minOf(target, (current * 1.15).toInt()); changed = now
        return current
    }
}
