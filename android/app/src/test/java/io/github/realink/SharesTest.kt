package io.github.realink

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

class SharesTest {
    @Test fun linksFromBrowsersAndPlainText() {
        assertEquals("https://example.org/a?b=1", Shares.webLink("https://example.org/a?b=1"))
        assertEquals("https://example.org/news", Shares.webLink("Big news story\nhttps://example.org/news"))
        assertNull(Shares.webLink("no link here"))
        assertNull(Shares.webLink(null))
        assertNull(Shares.webLink("A long note\nwith several lines\nand https://example.org somewhere\nmore text"))
    }

    @Test fun colourHex() {
        assertEquals("#1a2b3c", Shares.hex(0xFF1A2B3C.toInt()))
    }
}
