package io.github.realink

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test
import java.io.File
import java.nio.file.Files

class FoldersTest {
    private val root = Files.createTempDirectory("store").toFile().apply {
        File(this, "DCIM").mkdir()
        File(this, "b.txt").writeText("hi")
        File(this, "A.pdf").writeText("x")
        File(this, ".hidden").writeText("x")
    }

    @Test fun staysInsideStorage() {
        assertEquals(File(root, "DCIM").canonicalFile, Folders.resolve(root, "/DCIM"))
        assertEquals(root.canonicalFile, Folders.resolve(root, ""))
        assertNull(Folders.resolve(root, "../etc"))
        assertNull(Folders.resolve(root, "DCIM/../../x"))
    }

    @Test fun foldersFirstHiddenSkipped() {
        val names = Folders.list(root).let { a -> (0 until a.length()).map { a.getJSONObject(it).getString("name") } }
        assertEquals(listOf("DCIM", "A.pdf", "b.txt"), names)
        assertEquals(2L, Folders.list(root).getJSONObject(2).getLong("size"))
    }
}
