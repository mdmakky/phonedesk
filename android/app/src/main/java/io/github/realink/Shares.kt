package io.github.realink

/** What a share from another app means for the PC. Pure, so it runs in JVM tests. */
object Shares {
    private val web = Regex("""https?://\S+""")

    /** The web link in shared text, when the share is a link (browsers add the page title before it). */
    fun webLink(text: String?): String? {
        val link = text?.let { web.find(it)?.value?.trimEnd('.', ',', ')', '"', '\'') } ?: return null
        val rest = text.replace(link, "").trim()
        return if (link.length <= 2048 && rest.length <= 300 && '\n' !in rest.trim('\n')) link else null
    }

    fun hex(argb: Int) = "#%06x".format(argb and 0xFFFFFF)
}
