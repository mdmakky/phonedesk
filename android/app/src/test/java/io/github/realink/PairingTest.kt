package io.github.realink

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

class PairingTest {
    private val fp = "ab".repeat(32)

    @Test fun readsThePcQrText() {
        val offer = parseOffer("realink://pair?h=192.168.1.2&p=47820&f=$fp&c=123456&n=My%20PC%20%231")!!
        assertEquals(PairOffer("192.168.1.2", 47820, fp, "123456", "My PC #1"), offer)
    }

    @Test fun rejectsAnythingElse() {
        val bad = listOf(
            "https://pair?h=1.2.3.4&p=47820&f=$fp&c=123456&n=x",
            "realink://pair?h=1.2.3.4&p=47820&f=XYZ&c=123456&n=x",
            "realink://pair?h=1.2.3.4&p=47820&f=$fp&c=12345&n=x",
            "realink://pair?h=1.2.3.4&p=99999&f=$fp&c=123456&n=x",
            "realink://pair?p=47820&f=$fp&c=123456&n=x",
            "nonsense",
        )
        for (text in bad) assertNull(text, parseOffer(text))
    }
}
