package io.github.realink

import org.json.JSONException
import org.json.JSONObject
import java.io.ByteArrayOutputStream
import java.nio.ByteBuffer

/** Same framing as the PC: 4-byte big-endian length, then a UTF-8 JSON object with a string "type". */
object Frames {
    const val MAX = 16 * 1024 * 1024

    class ProtocolError(message: String) : Exception(message)

    private fun check(message: JSONObject): JSONObject {
        if (message.opt("type") !is String) throw ProtocolError("a message needs a string type")
        return message
    }

    fun encode(message: JSONObject): ByteArray {
        check(message)
        if (!message.has("v")) message.put("v", 1)
        val payload = message.toString().toByteArray(Charsets.UTF_8)
        if (payload.size > MAX) throw ProtocolError("message too large")
        return ByteBuffer.allocate(4 + payload.size).putInt(payload.size).put(payload).array()
    }

    class Reader {
        private val buffer = ByteArrayOutputStream()

        fun feed(data: ByteArray): List<JSONObject> {
            buffer.write(data)
            var bytes = buffer.toByteArray()
            val out = mutableListOf<JSONObject>()
            while (bytes.size >= 4) {
                val size = ByteBuffer.wrap(bytes, 0, 4).int
                if (size < 0 || size > MAX) throw ProtocolError("frame too large")
                if (bytes.size < 4 + size) break
                val text = String(bytes, 4, size, Charsets.UTF_8)
                val message = try {
                    JSONObject(text)
                } catch (e: JSONException) {
                    throw ProtocolError("frame is not a JSON object")
                }
                out += check(message)
                bytes = bytes.copyOfRange(4 + size, bytes.size)
            }
            buffer.reset()
            buffer.write(bytes)
            return out
        }
    }
}
