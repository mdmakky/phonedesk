package io.github.realink

import android.app.Notification
import android.app.RemoteInput
import android.content.Context
import android.content.Intent
import android.graphics.Bitmap
import android.graphics.Canvas
import android.os.Bundle
import android.service.notification.NotificationListenerService
import android.service.notification.StatusBarNotification
import android.util.Base64
import androidx.core.app.NotificationManagerCompat
import org.json.JSONArray
import java.io.ByteArrayOutputStream

/** Reads this phone's notifications for the PC, and answers dismiss and reply from it. */
class NotificationBridge : NotificationListenerService() {
    companion object {
        @Volatile var instance: NotificationBridge? = null
        fun granted(context: Context) =
            NotificationManagerCompat.getEnabledListenerPackages(context).contains(context.packageName)
    }

    private val icons = HashMap<String, String>()

    override fun onListenerConnected() {
        instance = this
        Bridge.send(msg("notifications.access", "granted" to true))
        sendAll()
    }

    override fun onListenerDisconnected() {
        instance = null
    }

    override fun onNotificationPosted(sbn: StatusBarNotification) {
        toJson(sbn)?.let(Bridge::send)
    }

    override fun onNotificationRemoved(sbn: StatusBarNotification) {
        Bridge.send(msg("notification.removed", "id" to sbn.key))
    }

    fun sendAll() {
        val items = JSONArray()
        (try { activeNotifications } catch (e: SecurityException) { null })?.forEach { sbn -> toJson(sbn)?.let(items::put) }
        Bridge.send(msg("notifications.all", "items" to items))
    }

    fun dismiss(key: String) = try { cancelNotification(key) } catch (e: Exception) {}

    fun reply(key: String, text: String) {
        val sbn = activeNotifications?.firstOrNull { it.key == key } ?: return
        val action = replyAction(sbn.notification) ?: return
        val inputs = action.remoteInputs ?: return
        val results = Bundle().apply { inputs.forEach { putCharSequence(it.resultKey, text) } }
        val intent = Intent().addFlags(Intent.FLAG_RECEIVER_FOREGROUND)
        RemoteInput.addResultsToIntent(inputs, intent, results)
        try { action.actionIntent.send(this, 0, intent) } catch (e: Exception) {}
    }

    private fun replyAction(n: Notification) =
        n.actions?.firstOrNull { a -> a.remoteInputs?.any { it.allowFreeFormInput } == true }

    private fun toJson(sbn: StatusBarNotification): org.json.JSONObject? {
        val n = sbn.notification
        val extras = n.extras
        val title = extras.getCharSequence(Notification.EXTRA_TITLE)?.toString()
        val text = (extras.getCharSequence(Notification.EXTRA_BIG_TEXT)
            ?: extras.getCharSequence(Notification.EXTRA_TEXT))?.toString()
        val ongoing = n.flags and Notification.FLAG_ONGOING_EVENT != 0
        val summary = n.flags and Notification.FLAG_GROUP_SUMMARY != 0
        val media = n.category == Notification.CATEGORY_TRANSPORT || extras.containsKey(Notification.EXTRA_MEDIA_SESSION)
        if (!Notes.forward(ongoing, summary, sbn.packageName, packageName, title, text, media)) return null
        return Notes.toJson(sbn.key, label(sbn.packageName), title.orEmpty(), text.orEmpty(),
            icon(sbn.packageName), sbn.isClearable, replyAction(n) != null)
    }

    private fun label(pkg: String) = try {
        packageManager.getApplicationLabel(packageManager.getApplicationInfo(pkg, 0)).toString()
    } catch (e: Exception) { pkg }

    /** The app icon as a 48 px PNG in base64, drawn once per app. */
    private fun icon(pkg: String) = icons.getOrPut(pkg) {
        try {
            val drawable = packageManager.getApplicationIcon(pkg)
            val bitmap = Bitmap.createBitmap(48, 48, Bitmap.Config.ARGB_8888)
            drawable.setBounds(0, 0, 48, 48)
            drawable.draw(Canvas(bitmap))
            val out = ByteArrayOutputStream()
            bitmap.compress(Bitmap.CompressFormat.PNG, 100, out)
            Base64.encodeToString(out.toByteArray(), Base64.NO_WRAP)
        } catch (e: Exception) { "" }
    }
}
