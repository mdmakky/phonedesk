package io.github.realink

import org.junit.Assert.assertEquals
import org.junit.Test

class AppsTest {
    @Test fun recentIsNewestFirstLaunchableOnly() {
        val used = mapOf("org.chat" to 30L, "org.mail" to 50L, "com.android.systemui" to 90L, "org.old" to 0L)
        assertEquals(listOf("org.mail", "org.chat"),
            Apps.recentPackages(used, setOf("org.chat", "org.mail", "org.old")))
        assertEquals(listOf("org.mail"), Apps.recentPackages(used, setOf("org.chat", "org.mail"), limit = 1))
    }
}
