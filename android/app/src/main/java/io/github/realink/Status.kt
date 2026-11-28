package io.github.realink

import org.json.JSONObject

/** Phone state in the PC's wire shape. Pure, so it runs in JVM tests. */
object Status {
    // TelephonyManager.NETWORK_TYPE_* values
    fun networkName(type: Int) = when (type) {
        20 -> "5G"
        13, 19 -> "LTE"
        15 -> "H+"
        8, 9, 10 -> "H"
        3, 5, 6, 12, 14, 17 -> "3G"
        2 -> "E"
        1, 16 -> "G"
        else -> ""
    }

    /** NotificationManager interruption filter: 1 = all (off); 2, 3, 4 = some form of do not disturb. */
    fun dnd(filter: Int) = filter in 2..4

    fun bars(level: Int) = level.coerceIn(0, 4)

    fun toJson(dnd: Boolean, ringer: Int, bars: Int?, network: String, title: String?, artist: String?,
               playing: Boolean, app: String = "", position: Long? = null, duration: Long? = null,
               volume: Pair<Int, Int>? = null): JSONObject = msg("status",
        "dnd" to dnd, "ringer" to ringer,
        "signal" to (bars?.let { JSONObject().put("bars", bars(it)).put("type", network) } ?: JSONObject.NULL),
        "media" to (title?.let {
            JSONObject().put("title", it.take(200)).put("artist", (artist ?: "").take(200)).put("playing", playing)
                .put("app", app.take(100)).apply {
                    position?.takeIf { p -> p >= 0 }?.let { p -> put("position", p) }
                    duration?.takeIf { d -> d > 0 }?.let { d -> put("duration", d) }
                }
        } ?: JSONObject.NULL),
        "volume" to (volume?.let { (level, max) -> JSONObject().put("level", level).put("max", max) } ?: JSONObject.NULL))
}
