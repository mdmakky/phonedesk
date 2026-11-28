package io.github.realink

import org.junit.Assert.assertEquals
import org.junit.Test

class RecordsTest {
    @Test fun smsRowBecomesTheWireObject() {
        val json = Records.sms(id = 10, thread = 3, address = "+8801700000001", body = "hi", date = 99, type = 1, read = 0)
        assertEquals(3, json.getInt("thread"))
        assertEquals(10, json.getInt("uid"))
        assertEquals("+8801700000001", json.getJSONArray("numbers").getString(0))
        assertEquals(true, json.getBoolean("incoming"))
        assertEquals(false, json.getBoolean("read"))
        assertEquals(false, Records.sms(1, 1, null, null, 1, 2, 1).getBoolean("incoming"))  // sent
        assertEquals(0, Records.sms(1, 1, null, null, 1, 2, 1).getJSONArray("numbers").length())
    }

    @Test fun newestPerThreadKeepsOrder() {
        val rows = listOf(Records.sms(5, 1, "a", "new", 300, 1, 1), Records.sms(4, 2, "b", "x", 200, 1, 1),
                          Records.sms(3, 1, "a", "old", 100, 1, 1))
        val newest = Records.newestPerThread(rows)
        assertEquals(listOf(5, 4), newest.map { it.getInt("uid") })
    }

    @Test fun callKindsMatchThePc() {
        assertEquals("Incoming", Records.callKind(1))
        assertEquals("Outgoing", Records.callKind(2))
        assertEquals("Missed", Records.callKind(3))
        assertEquals("Missed", Records.callKind(5))   // rejected shows as missed
        assertEquals("", Records.callKind(99))
    }

    @Test fun contactsGroupNumbersByName() {
        val grouped = Records.contacts(listOf("Ma" to "017", "Ma" to "018", "Ma" to "017", "Desk" to "123"))
        assertEquals(2, grouped.size)
        assertEquals(listOf("017", "018"), (0 until 2).map { grouped[0].getJSONArray("numbers").getString(it) })
    }
}
