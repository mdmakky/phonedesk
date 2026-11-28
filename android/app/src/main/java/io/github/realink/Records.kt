package io.github.realink

import org.json.JSONArray
import org.json.JSONObject

/** Turns phone database rows into the wire objects the PC expects. Pure, so it runs in JVM tests. */
object Records {
    private const val INBOX = 1

    fun sms(id: Long, thread: Long, address: String?, body: String?, date: Long, type: Int, read: Int): JSONObject =
        JSONObject().put("thread", thread).put("uid", id).put("body", (body ?: "").take(Notes.LIMIT))
            .put("numbers", JSONArray().apply { if (!address.isNullOrBlank()) put(address) })
            .put("date", date).put("incoming", type == INBOX).put("read", read != 0)

    fun newestPerThread(rows: List<JSONObject>): List<JSONObject> {
        val seen = HashSet<Long>()
        return rows.filter { seen.add(it.getLong("thread")) }  // rows come newest first
    }

    fun callKind(type: Int) = when (type) {
        1 -> "Incoming"
        2 -> "Outgoing"
        3, 5 -> "Missed"  // 5 = rejected
        else -> ""
    }

    fun contacts(rows: List<Pair<String, String>>): List<JSONObject> =
        rows.groupBy({ it.first }, { it.second }).map { (name, numbers) ->
            JSONObject().put("name", name).put("numbers", JSONArray(numbers.distinct()))
        }
}
