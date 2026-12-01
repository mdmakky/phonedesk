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

    @Test fun bitrateFollowsTheWifi() {
        val rate = Bitrate(3_000_000)
        assertEquals(2_100_000, rate.lower(1_000))
        assertEquals(null, rate.lower(1_200))          // not twice within half a second
        assertEquals(1_470_000, rate.lower(1_600))
        assertEquals(null, rate.raise(3_000))          // two clean seconds first
        assertEquals(1_690_499, rate.raise(3_700))     // 1.47 M x 1.15, truncated
        repeat(20) { rate.lower(10_000L + it * 600) }
        assertEquals(800_000, rate.current)            // never below the floor
    }

    @Test fun framesInFlightSurviveCounterWrap() {
        assertEquals(2, Mirror.inFlight(5, 3))
        assertEquals(2, Mirror.inFlight(Int.MIN_VALUE + 1, Int.MAX_VALUE))  // sent wrapped, acked not yet
    }
}
