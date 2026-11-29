package io.github.realink

import org.json.JSONArray
import org.json.JSONObject
import java.io.File

/** Phone storage as the PC browses it. java.io only, so it runs in JVM tests. */
object Folders {
    /** A path the PC sent, inside root; null when it would leave root (.., links). */
    fun resolve(root: File, relative: String): File? {
        val base = root.canonicalFile
        val target = File(base, relative.trimStart('/')).canonicalFile
        return target.takeIf { it == base || it.path.startsWith(base.path + File.separator) }
    }

    /** Folders first, then files, by name; hidden entries left out. */
    fun list(dir: File): JSONArray {
        val entries = (dir.listFiles() ?: emptyArray()).filter { !it.name.startsWith(".") }
            .sortedWith(compareBy<File>({ !it.isDirectory }, { it.name.lowercase() }))
        return JSONArray(entries.map {
            JSONObject().put("name", it.name).put("dir", it.isDirectory)
                .put("size", if (it.isDirectory) 0 else it.length()).put("mtime", it.lastModified())
        })
    }
}
