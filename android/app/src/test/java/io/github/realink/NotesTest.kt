package io.github.realink

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class NotesTest {
    private val own = "io.github.realink"

    @Test fun forwardsOnlyUsefulNotifications() {
        assertTrue(Notes.forward(false, false, "com.whatsapp", own, "Ayesha", "hi"))
        assertTrue(Notes.forward(false, false, "com.whatsapp", own, null, "only text"))
        assertFalse(Notes.forward(true, false, "com.spotify", own, "Song", "Artist"))   // ongoing
        assertFalse(Notes.forward(false, true, "com.whatsapp", own, "2 chats", "x"))  // group summary
        assertFalse(Notes.forward(false, false, own, own, "Connected", "x"))           // our own
        assertFalse(Notes.forward(false, false, "com.x", own, " ", null))              // empty
    }

    @Test fun jsonMatchesThePcAndCutsLongText() {
        val json = Notes.toJson("k1", "Chat", "Ayesha", "x".repeat(5000), "", true, false)
        assertEquals("notification.posted", json.getString("type"))
        assertEquals("k1", json.getString("id"))
        assertEquals(4000, json.getString("text").length)
        assertTrue(json.getBoolean("dismissable"))
        assertFalse(json.getBoolean("replyable"))
    }

    @org.junit.Test fun playersStayInTheMediaCard() {
        org.junit.Assert.assertFalse(Notes.forward(false, false, "com.music", "me", "Song", "Band", media = true))
        org.junit.Assert.assertTrue(Notes.forward(false, false, "com.chat", "me", "Ayesha", "hi"))
    }
}
