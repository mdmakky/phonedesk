package io.github.realink

import java.net.URI
import java.net.URLDecoder

/** What the PC's pairing QR code says. */
data class PairOffer(val host: String, val port: Int, val fingerprint: String, val code: String, val name: String)

fun parseOffer(text: String): PairOffer? {
    val uri = try { URI(text) } catch (e: Exception) { return null }
    if (uri.scheme != "realink" || uri.host != "pair") return null
    val query = (uri.rawQuery ?: return null).split("&").mapNotNull {
        val parts = it.split("=", limit = 2)
        if (parts.size == 2) parts[0] to URLDecoder.decode(parts[1], "UTF-8") else null
    }.toMap()
    val host = query["h"]?.takeIf { it.isNotBlank() } ?: return null
    val port = query["p"]?.toIntOrNull()?.takeIf { it in 1..65535 } ?: return null
    val fingerprint = query["f"]?.takeIf { Regex("[0-9a-f]{64}").matches(it) } ?: return null
    val code = query["c"]?.takeIf { Regex("\\d{6}").matches(it) } ?: return null
    return PairOffer(host, port, fingerprint, code, query["n"] ?: "PC")
}
