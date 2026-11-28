package io.github.realink

import android.Manifest
import android.content.Context
import android.content.pm.PackageManager
import android.database.ContentObserver
import android.os.Handler
import android.os.HandlerThread
import android.provider.CallLog
import android.provider.ContactsContract
import android.provider.Telephony
import android.telephony.SmsManager
import org.json.JSONArray
import org.json.JSONObject

/** SMS, contacts and call history for the PC. All queries run on the link thread, never the UI. */
class PhoneData(private val context: Context) {
    companion object {
        val PERMISSIONS = arrayOf(Manifest.permission.READ_SMS, Manifest.permission.SEND_SMS,
            Manifest.permission.READ_CONTACTS, Manifest.permission.READ_CALL_LOG, Manifest.permission.READ_PHONE_STATE)
        fun granted(context: Context) =
            PERMISSIONS.all { context.checkSelfPermission(it) == PackageManager.PERMISSION_GRANTED }
    }

    private val resolver = context.contentResolver
    private var newestSeen = 0L
    private var observer: ContentObserver? = null
    private val observerThread = HandlerThread("realink-sms").apply { start() }

    private fun allowed(permission: String) = context.checkSelfPermission(permission) == PackageManager.PERMISSION_GRANTED

    private fun smsRows(selection: String?, args: Array<String>?, limit: Int): List<JSONObject> {
        if (!allowed(Manifest.permission.READ_SMS)) return emptyList()
        val out = mutableListOf<JSONObject>()
        resolver.query(Telephony.Sms.CONTENT_URI,
            arrayOf(Telephony.Sms._ID, Telephony.Sms.THREAD_ID, Telephony.Sms.ADDRESS, Telephony.Sms.BODY,
                Telephony.Sms.DATE, Telephony.Sms.TYPE, Telephony.Sms.READ),
            selection, args, "${Telephony.Sms.DATE} DESC")?.use { c ->
            while (c.moveToNext() && out.size < limit) {
                out += Records.sms(c.getLong(0), c.getLong(1), c.getString(2), c.getString(3), c.getLong(4), c.getInt(5), c.getInt(6))
            }
        }
        return out
    }

    /** Remember the newest message so later changes can be reported, without reading every message. */
    fun markNewest() {
        newestSeen = maxOf(newestSeen, smsRows(null, null, 1).firstOrNull()?.getLong("uid") ?: 0L)
    }

    fun conversations(): JSONObject {
        val rows = smsRows(null, null, 5000)
        rows.firstOrNull()?.let { newestSeen = maxOf(newestSeen, it.getLong("uid")) }
        return msg("sms.conversations", "items" to JSONArray(Records.newestPerThread(rows)))
    }

    fun thread(thread: Long, count: Int): JSONObject =
        msg("sms.thread", "thread" to thread,
            "items" to JSONArray(smsRows("${Telephony.Sms.THREAD_ID} = ?", arrayOf(thread.toString()), count.coerceIn(1, 200))))

    fun send(numbers: List<String>, text: String): JSONObject = try {
        require(numbers.isNotEmpty() && text.isNotBlank()) { "nothing to send" }
        val sms = context.getSystemService(SmsManager::class.java) ?: @Suppress("DEPRECATION") SmsManager.getDefault()
        for (number in numbers) sms.sendMultipartTextMessage(number, null, sms.divideMessage(text), null, null)
        msg("sms.sent", "ok" to true)
    } catch (e: Exception) {
        msg("sms.sent", "ok" to false, "reason" to (e.message ?: "could not send"))
    }

    fun phonebook(): JSONObject {
        val contacts = mutableListOf<Pair<String, String>>()
        if (allowed(Manifest.permission.READ_CONTACTS)) {
            resolver.query(ContactsContract.CommonDataKinds.Phone.CONTENT_URI,
                arrayOf(ContactsContract.CommonDataKinds.Phone.DISPLAY_NAME, ContactsContract.CommonDataKinds.Phone.NUMBER),
                null, null, null)?.use { c ->
                while (c.moveToNext()) {
                    val name = c.getString(0) ?: continue
                    val number = c.getString(1) ?: continue
                    contacts += name to number
                }
            }
        }
        val calls = JSONArray()
        if (allowed(Manifest.permission.READ_CALL_LOG)) {
            resolver.query(CallLog.Calls.CONTENT_URI,
                arrayOf(CallLog.Calls.NUMBER, CallLog.Calls.CACHED_NAME, CallLog.Calls.TYPE, CallLog.Calls.DATE),
                null, null, "${CallLog.Calls.DATE} DESC")?.use { c ->
                while (c.moveToNext() && calls.length() < 300) {
                    calls.put(JSONObject().put("number", c.getString(0) ?: "").put("name", c.getString(1) ?: "")
                        .put("kind", Records.callKind(c.getInt(2))).put("date", c.getLong(3)))
                }
            }
        }
        return msg("phonebook", "contacts" to JSONArray(Records.contacts(contacts)), "calls" to calls)
    }

    /** Report new messages to the PC as they arrive. */
    fun watch() {
        if (observer != null || !allowed(Manifest.permission.READ_SMS)) return
        observer = object : ContentObserver(Handler(observerThread.looper)) {
            override fun onChange(selfChange: Boolean) {
                val fresh = smsRows("${Telephony.Sms._ID} > ?", arrayOf(newestSeen.toString()), 50)
                if (fresh.isEmpty()) return
                newestSeen = fresh.maxOf { it.getLong("uid") }
                Bridge.send(msg("sms.changed", "items" to JSONArray(fresh)))
            }
        }.also { resolver.registerContentObserver(Telephony.Sms.CONTENT_URI, true, it) }
    }

    fun stop() {
        observer?.let(resolver::unregisterContentObserver)
        observerThread.quitSafely()
    }
}
