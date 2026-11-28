package io.github.realink

import org.junit.Assert.assertEquals
import org.junit.Test

class StatusTest {
    @Test fun networkNames() {
        assertEquals("LTE", Status.networkName(13))
        assertEquals("5G", Status.networkName(20))
        assertEquals("H+", Status.networkName(15))
        assertEquals("3G", Status.networkName(3))
        assertEquals("E", Status.networkName(2))
        assertEquals("", Status.networkName(0))
    }

    @Test fun dndAndBars() {
        assertEquals(false, Status.dnd(1))   // INTERRUPTION_FILTER_ALL
        assertEquals(true, Status.dnd(2))    // PRIORITY
        assertEquals(true, Status.dnd(3))    // NONE
        assertEquals(false, Status.dnd(0))   // unknown counts as off
        assertEquals(4, Status.bars(9))
        assertEquals(0, Status.bars(-1))
    }

    @Test fun mediaShapeMatchesThePc() {
        val json = Status.toJson(dnd = true, ringer = 1, bars = 3, network = "LTE", title = "Song", artist = null, playing = true)
        assertEquals("status", json.getString("type"))
        assertEquals(3, json.getJSONObject("signal").getInt("bars"))
        assertEquals("", json.getJSONObject("media").getString("artist"))
        assertEquals(true, Status.toJson(false, 2, null, "", null, null, false).isNull("media"))
        assertEquals(true, Status.toJson(false, 2, null, "", null, null, false).isNull("signal"))
    }
}
