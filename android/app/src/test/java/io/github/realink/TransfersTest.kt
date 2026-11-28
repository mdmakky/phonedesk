package io.github.realink

import org.junit.Assert.assertEquals
import org.junit.Test

class TransfersTest {
    @Test fun safeNamesMatchThePc() {
        val cases = mapOf("../../etc/passwd" to "passwd", "a/b\\c.txt" to "c.txt", "" to "file", ".." to "file",
            ".bashrc" to "bashrc", "ছবি 1.jpg" to "ছবি 1.jpg", "x\u0000\ny.png" to "xy.png")
        for ((given, wanted) in cases) assertEquals(given, wanted, Transfers.safeName(given))
        assertEquals("a".repeat(196) + ".jpg", Transfers.safeName("a".repeat(300) + ".jpg"))
    }

    @Test fun screenshotsAreRecognised() {
        org.junit.Assert.assertTrue(Transfers.isScreenshot("DCIM/Screenshots/", "Screenshot_1.jpg"))
        org.junit.Assert.assertTrue(Transfers.isScreenshot("Pictures/Screenshots/", "img.png"))
        org.junit.Assert.assertFalse(Transfers.isScreenshot("DCIM/Camera/", "IMG_1.jpg"))
        org.junit.Assert.assertFalse(Transfers.isScreenshot(null, null))
    }

    @Test fun incomingCountsBytes() {
        val t = Transfers.Progress(size = 5)
        assertEquals(true, t.add(3))
        assertEquals(true, t.add(2))
        assertEquals(true, t.complete)
        assertEquals(false, Transfers.Progress(size = 2).add(3))  // more than announced
    }
}
