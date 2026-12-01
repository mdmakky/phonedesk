package io.github.realink

import org.json.JSONObject
import java.io.IOException
import java.io.InputStream
import java.io.OutputStream
import javax.net.ssl.SSLSocket

interface Sender {
    fun send(message: JSONObject)
}

/** One open connection to the PC. Writes are thread-safe. */
class Link(private val socket: SSLSocket) : Sender {
    val input: InputStream = socket.inputStream  // the video link reads frame acknowledgements here
    val output: OutputStream = socket.outputStream  // the video link writes raw packets here
    private val reader = Frames.Reader()
    private val pending = ArrayDeque<JSONObject>()

    override fun send(message: JSONObject) = synchronized(output) {
        output.write(Frames.encode(message))
        output.flush()
    }

    fun receive(): JSONObject {
        val buffer = ByteArray(65536)
        while (pending.isEmpty()) {
            val n = input.read(buffer)
            if (n < 0) throw IOException("PC closed the connection")
            pending.addAll(reader.feed(buffer.copyOf(n)))
        }
        return pending.removeFirst()
    }

    /** TLS close writes a close_notify, which Android forbids on the main thread; then close it off that thread. */
    fun close() {
        try {
            socket.close()
        } catch (e: android.os.NetworkOnMainThreadException) {
            Thread { try { socket.close() } catch (e: Exception) {} }.start()
        } catch (e: IOException) {}
    }
}

/** The live link, shared by the service and the notification listener. */
object Bridge {
    @Volatile var link: Sender? = null
    @Volatile var pc: Pair<String, Int>? = null  // where the live link goes; the video link opens beside it
    // Android calls listeners on the main thread, where network writes throw; one writer keeps order
    private val writer = java.util.concurrent.Executors.newSingleThreadExecutor()

    fun send(message: JSONObject) = writer.execute {
        try { link?.send(message) } catch (e: Exception) {}
    }

    /** Waits until written, so a large file is never queued whole in memory. Never call on the main thread. */
    fun sendNow(message: JSONObject) {
        writer.submit { link?.send(message) }.get()
    }
}

fun msg(type: String, vararg fields: Pair<String, Any?>) =
    JSONObject().put("type", type).apply { fields.forEach { (k, v) -> put(k, v) } }

/** Pair with the PC from its QR code. Returns null on success, or a message to show. */
fun pair(store: Store, offer: PairOffer): String? {
    val link = try {
        Link(openPinned(offer.host, offer.port, offer.fingerprint))
    } catch (e: NotThePairedPc) {
        return "That address answered, but it is not the PC that showed this code."
    } catch (e: IOException) {
        return "Could not reach the PC. Check both are on the same Wi-Fi."
    }
    try {
        link.send(msg("pair.request", "code" to offer.code, "id" to store.phoneId,
            "name" to store.phoneName, "model" to android.os.Build.MODEL))
        val reply = link.receive()
        if (reply.optString("type") != "pair.accepted") return "The PC refused the code. Show a new code and try again."
        val token = reply.optString("token")
        if (!Regex("[0-9a-f]{64}").matches(token)) return "The PC sent an unexpected answer."
        store.savePairing(offer, token)
        return null
    } catch (e: Exception) {
        return "Pairing was interrupted. Try again."
    } finally {
        link.close()
    }
}
