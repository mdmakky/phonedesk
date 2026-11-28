package io.github.realink

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

class StepsTest {
    @Test fun nextIsTheFirstMissingInOrder() {
        val granted = Steps.ALL.associate { it.id to true } + ("photos" to false) + ("battery" to false)
        val state = Steps.state(granted)
        assertEquals("photos", state.next?.id)
        assertEquals(Steps.ALL.size - 2, state.done.size)
        assertEquals(2, state.left)
    }

    @Test fun allDoneAndUnknownCountsAsMissing() {
        assertNull(Steps.state(Steps.ALL.associate { it.id to true }).next)
        assertEquals(Steps.ALL.first().id, Steps.state(emptyMap()).next?.id)
    }

    @Test fun headline() {
        assertEquals("One step left", Steps.headline(1))
        assertEquals("3 steps left", Steps.headline(3))
        assertEquals("All set", Steps.headline(0))
    }
}
