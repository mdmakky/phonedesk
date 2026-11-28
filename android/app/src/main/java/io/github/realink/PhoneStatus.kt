package io.github.realink

import android.Manifest
import android.app.NotificationManager
import android.content.ComponentName
import android.content.Context
import android.content.pm.PackageManager
import android.graphics.Bitmap
import android.media.AudioManager
import android.media.MediaMetadata
import android.media.session.MediaController
import android.media.session.MediaSessionManager
import android.media.session.PlaybackState
import android.service.notification.NotificationListenerService
import android.os.SystemClock
import android.telephony.TelephonyManager
import android.util.Base64
import java.io.ByteArrayOutputStream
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
    private var lastTrack: String? = null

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
        val state = media?.playbackState
        val playing = state?.state == PlaybackState.STATE_PLAYING
        // the player reports where it was at a moment; move that on to now while it plays
        val position = state?.position?.takeIf { it >= 0 }?.let { at ->
            if (playing) at + ((SystemClock.elapsedRealtime() - state.lastPositionUpdateTime) * state.playbackSpeed).toLong()
            else at
        }?.let { it / 1000 * 1000 }  // whole seconds, so a paused player does not resend
        val duration = media?.metadata?.getLong(MediaMetadata.METADATA_KEY_DURATION)
        val volume = audio.getStreamVolume(AudioManager.STREAM_MUSIC) to audio.getStreamMaxVolume(AudioManager.STREAM_MUSIC)
        return Status.toJson(Status.dnd(notifications.currentInterruptionFilter), audio.ringerMode, bars, network,
            title, artist, playing, appName(media?.packageName), position, duration, volume)
    }

    private fun appName(packageName: String?): String = packageName?.let {
        try { context.packageManager.getApplicationLabel(context.packageManager.getApplicationInfo(it, 0)).toString() }
        catch (e: PackageManager.NameNotFoundException) { "" }
    } ?: ""

    /** Album art goes on its own, only when the track changes; the status poll stays small. */
    private fun sendArt(force: Boolean) {
        val media = controller()
        val metadata = media?.metadata
        val track = listOf(media?.packageName, metadata?.getString(MediaMetadata.METADATA_KEY_TITLE),
            metadata?.getString(MediaMetadata.METADATA_KEY_ARTIST)).joinToString("|")
        if (!force && track == lastTrack) return
        lastTrack = track
        val art = metadata?.getBitmap(MediaMetadata.METADATA_KEY_ALBUM_ART)
            ?: metadata?.getBitmap(MediaMetadata.METADATA_KEY_ART)
            ?: metadata?.getBitmap(MediaMetadata.METADATA_KEY_DISPLAY_ICON)
        val data = art?.let {
            val scale = 160f / maxOf(it.width, it.height, 1)
            val small = if (scale < 1) Bitmap.createScaledBitmap(it, (it.width * scale).toInt().coerceAtLeast(1),
                (it.height * scale).toInt().coerceAtLeast(1), true) else it
            val out = ByteArrayOutputStream()
            small.compress(Bitmap.CompressFormat.JPEG, 82, out)
            Base64.encodeToString(out.toByteArray(), Base64.NO_WRAP)
        } ?: ""
        Bridge.send(msg("media.art", "data" to data))
    }

    /** Send the status when it differs from what the PC last got. Call from a background thread. */
    fun sendIfChanged(force: Boolean = false) {
        val now = read()
        val text = now.toString()
        if (force || text != last) {
            last = text
            Bridge.send(now)
        }
        sendArt(force)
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

    fun seek(ms: Long) {
        controller()?.transportControls?.seekTo(ms.coerceAtLeast(0))
        sendIfChanged(force = true)
    }

    fun setVolume(level: Int) {
        val max = audio.getStreamMaxVolume(AudioManager.STREAM_MUSIC)
        try { audio.setStreamVolume(AudioManager.STREAM_MUSIC, level.coerceIn(0, max), 0) } catch (e: SecurityException) {}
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
