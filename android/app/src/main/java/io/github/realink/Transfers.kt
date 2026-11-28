package io.github.realink

/** Rules shared with the PC for files sent over the link. Pure, so it runs in JVM tests. */
object Transfers {
    const val CHUNK = 512 * 1024

    /** A new image the PC should hear about at once: anything saved under a Screenshots folder. */
    fun isScreenshot(relativePath: String?, name: String?) =
        relativePath?.contains("Screenshots", ignoreCase = true) == true ||
            name?.startsWith("Screenshot", ignoreCase = true) == true

    fun safeName(name: String): String {
        val base = name.split('/', '\\').last().filter { !it.isISOControl() }.trim().trimStart('.')
        if (base.isEmpty()) return "file"
        val dot = base.lastIndexOf('.')
        val ext = if (dot > 0) base.substring(dot + 1) else ""
        if (dot > 0 && ext.length <= 10 && base.length > 200) return base.substring(0, 200 - ext.length - 1) + "." + ext
        return base.take(200)
    }

    class Progress(val size: Long) {
        var got = 0L
            private set
        val complete get() = got == size

        /** False once more bytes arrived than were announced. */
        fun add(bytes: Int): Boolean {
            got += bytes
            return got <= size
        }
    }
}
