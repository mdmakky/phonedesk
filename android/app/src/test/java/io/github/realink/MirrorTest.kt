package io.github.realink

import org.junit.Assert.assertArrayEquals
import org.junit.Assert.assertEquals
import org.junit.Test

class MirrorTest {
    @Test fun headerMatchesThePcReader() {
        val h = Mirror.header(5, 42, Mirror.CONFIG)
        assertArrayEquals(byteArrayOf(0, 0, 0, 14, 0, 0, 0, 0, 0, 0, 0, 42, 1), h)
    }

    @Test fun scaledKeepsShapeAndEncoderAlignment() {
        assertEquals(576 to 1280, Mirror.scaled(1080, 2400, 1280))
        assertEquals(720 to 1600, Mirror.scaled(720, 1600, 1920))
    }

    @Test fun pixelClampsToTheScreen() {
        assertEquals(0f, Mirror.pixel(-1.0, 1080))
        assertEquals(1079f, Mirror.pixel(1.0, 1080))
        assertEquals(539.5f, Mirror.pixel(0.5, 1080))
    }

    @Test fun cameraSizePrefersWideThatFits() {
        val sizes = listOf(4032 to 3024, 1920 to 1080, 1280 to 720, 1440 to 1080, 640 to 480)
        assertEquals(1280 to 720, Mirror.cameraSize(sizes, 1280))
        assertEquals(1920 to 1080, Mirror.cameraSize(sizes, 1920))
        assertEquals(640 to 480, Mirror.cameraSize(listOf(640 to 480, 4032 to 3024), 1280))
        assertEquals(null, Mirror.cameraSize(listOf(4032 to 3024), 1280))
    }

    @Test fun whileDroppingOnlyConfigAndKeyFramesGo() {
        assertEquals(true, Mirror.keep(0, dropping = false))
        assertEquals(false, Mirror.keep(0, dropping = true))
        assertEquals(true, Mirror.keep(Mirror.KEY, dropping = true))
        assertEquals(true, Mirror.keep(Mirror.CONFIG, dropping = true))
    }
}
