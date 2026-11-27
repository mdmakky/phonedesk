package io.github.realink

import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertThrows
import org.junit.Test
import java.nio.ByteBuffer

class FramesTest {
    private fun raw(payload: ByteArray) = ByteBuffer.allocate(4 + payload.size).putInt(payload.size).put(payload).array()

    @Test fun roundTripAddsVersion() {
        val got = Frames.Reader().feed(Frames.encode(JSONObject().put("type", "ring")))
        assertEquals(1, got.size)
        assertEquals("ring", got[0].getString("type"))
        assertEquals(1, got[0].getInt("v"))
    }

    @Test fun byteByByteAndTwoInOne() {
        val data = Frames.encode(JSONObject().put("type", "a")) + Frames.encode(JSONObject().put("type", "b").put("x", "ক"))
        val reader = Frames.Reader()
        val got = data.indices.flatMap { reader.feed(byteArrayOf(data[it])) }
        assertEquals(listOf("a", "b"), got.map { it.getString("type") })
        assertEquals("ক", got[1].getString("x"))
        assertEquals(2, Frames.Reader().feed(data).size)
    }

    @Test fun badFrames() {
        val tooBig = ByteBuffer.allocate(4).putInt(Frames.MAX + 1).array()
        for (bad in listOf(tooBig, raw("nope".toByteArray()), raw("[1]".toByteArray()),
                           raw("""{"type": 3}""".toByteArray()), raw("""{"x": 1}""".toByteArray()))) {
            assertThrows(Frames.ProtocolError::class.java) { Frames.Reader().feed(bad) }
        }
    }

    @Test fun matchesThePcFormat() {
        // the PC writes a 4-byte big-endian length and a UTF-8 JSON object
        val pc = raw("""{"v": 1, "type": "pair.accepted", "token": "ab"}""".toByteArray())
        assertEquals("ab", Frames.Reader().feed(pc)[0].getString("token"))
    }
}
