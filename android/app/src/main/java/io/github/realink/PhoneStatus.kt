package io.github.realink

import android.Manifest
import android.app.NotificationManager
import android.content.ComponentName
import android.content.Context
import android.content.pm.PackageManager
import android.media.AudioManager
import android.media.MediaMetadata
import android.media.session.MediaController
import android.media.session.MediaSessionManager
import android.media.session.PlaybackState
import android.service.notification.NotificationListenerService
import android.telephony.TelephonyManager
import org.json.JSONObject

/** Do not disturb, ringer, signal and media for the PC. */
class PhoneStatus(private val context: Context) {
    companion object {
        fun dndAllowed(context: Context) =
            context.getSystemService(NotificationManager::class.java).isNotificationPolicyAccessGranted
    }

    private val notifications = context.getSystemService(NotificationManager::class.java)
    private val audio = context.getSystemService(AudioManager::class.java)
    private val telephony = context.getSystemService(TelephonyManager::class.java)
    private var last = ""

    private fun controller(): MediaController? = try {
        context.getSystemService(MediaSessionManager::class.java)
            .getActiveSessions(ComponentName(context, NotificationBridge::class.java)).firstOrNull()
    } catch (e: SecurityException) { null }  // needs notification access

    fun read(): JSONObject {
        val network = if (context.checkSelfPermission(Manifest.permission.READ_PHONE_STATE) == PackageManager.PERMISSION_GRANTED)
            try { Status.networkName(telephony.dataNetworkType) } catch (e: SecurityException) { "" } else ""
        val bars = telephony.signalStrength?.level
        val media = controller()
        val title = media?.metadata?.getString(MediaMetadata.METADATA_KEY_TITLE)
        val artist = media?.metadata?.getString(MediaMetadata.METADATA_KEY_ARTIST)
        val playing = media?.playbackState?.state == PlaybackState.STATE_PLAYING
        return Status.toJson(Status.dnd(notifications.currentInterruptionFilter), audio.ringerMode, bars, network,
            title, artist, playing)
    }

    /** Send the status when it differs from what the PC last got. Call from a background thread. */
    fun sendIfChanged(force: Boolean = false) {
        val now = read()
        val text = now.toString()
        if (force || text != last) {
            last = text
            Bridge.send(now)
        }
    }

    fun setDnd(on: Boolean) {
        val filter = if (on) NotificationListenerService.INTERRUPTION_FILTER_PRIORITY
                     else NotificationListenerService.INTERRUPTION_FILTER_ALL
        val listener = NotificationBridge.instance
        try {
            if (listener != null) listener.requestInterruptionFilter(filter)
            else notifications.setInterruptionFilter(filter)
        } catch (e: SecurityException) {}
        sendIfChanged(force = true)
    }

    fun setRinger(mode: Int) {
        try { audio.ringerMode = mode } catch (e: SecurityException) {}  // silent needs DND access
        sendIfChanged(force = true)
    }

    fun media(action: String) {
        val media = controller() ?: return
        val controls = media.transportControls
        when (action) {
            "PlayPause" -> if (media.playbackState?.state == PlaybackState.STATE_PLAYING) controls.pause() else controls.play()
            "Next" -> controls.skipToNext()
            "Previous" -> controls.skipToPrevious()
        }
    }
}
