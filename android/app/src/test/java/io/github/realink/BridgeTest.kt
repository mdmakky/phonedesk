package io.github.realink

import org.json.JSONObject
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotEquals
import org.junit.Test
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit

class BridgeTest {
    @After fun reset() { Bridge.link = null }

    @Test fun sendsOffTheCallingThread() {
        // Android calls the notification listener on the main thread, where network writes are forbidden
        val done = CountDownLatch(1)
        var sentOn: Thread? = null
        var sentType = ""
        Bridge.link = object : Sender {
            override fun send(message: JSONObject) {
                sentOn = Thread.currentThread()
                sentType = message.getString("type")
                done.countDown()
            }
        }
        Bridge.send(msg("notification.posted"))
        done.await(2, TimeUnit.SECONDS)
        assertEquals("notification.posted", sentType)
        assertNotEquals(Thread.currentThread(), sentOn)
    }

    @Test fun failingLinkDoesNotThrow() {
        Bridge.link = object : Sender {
            override fun send(message: JSONObject) = throw java.io.IOException("gone")
        }
        Bridge.send(msg("ping"))
    }
}
