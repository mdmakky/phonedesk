package io.github.realink

import org.json.JSONObject

/** Which notifications go to the PC, and their wire form. Pure, so it runs in JVM tests. */
object Notes {
    const val LIMIT = 4000

    /** media: a player's notification; the PC shows players in its own media card instead. */
    fun forward(ongoing: Boolean, groupSummary: Boolean, packageName: String, own: String,
                title: String?, text: String?, media: Boolean = false): Boolean =
        !ongoing && !groupSummary && !media && packageName != own && !(title.isNullOrBlank() && text.isNullOrBlank())

    fun toJson(id: String, app: String, title: String, text: String, icon: String,
               dismissable: Boolean, replyable: Boolean): JSONObject =
        msg("notification.posted", "id" to id, "app" to app.take(LIMIT), "title" to title.take(LIMIT),
            "text" to text.take(LIMIT), "icon" to icon, "dismissable" to dismissable, "replyable" to replyable)
}
