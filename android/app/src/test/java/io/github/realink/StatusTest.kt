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

    @Test fun playerFieldsAndVolume() {
        val json = Status.toJson(false, 2, null, "", "Song", "Band", true, app = "Music",
            position = 61_000, duration = 200_000, volume = 7 to 15)
        val media = json.getJSONObject("media")
        assertEquals("Music", media.getString("app"))
        assertEquals(61_000L, media.getLong("position"))
        assertEquals(200_000L, media.getLong("duration"))
        assertEquals(7, json.getJSONObject("volume").getInt("level"))
        assertEquals(15, json.getJSONObject("volume").getInt("max"))
        // unknown length (players report 0 or -1) is left out
        val live = Status.toJson(false, 2, null, "", "Radio", null, true, position = 5_000, duration = 0)
        assertEquals(false, live.getJSONObject("media").has("duration"))
    }
}
