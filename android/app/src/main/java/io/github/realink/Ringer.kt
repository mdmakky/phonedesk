package io.github.realink

import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import android.media.AudioAttributes
import android.media.Ringtone
import android.media.RingtoneManager
import android.os.Handler
import android.os.Looper
import androidx.core.app.NotificationCompat

/** "Ring my phone": loud, on the alarm stream so silent mode does not hide it, for 30 seconds. */
object Ringer {
    private const val CHANNEL = "ring"
    private const val NOTIFICATION = 2
    private var ringtone: Ringtone? = null
    private val main = Handler(Looper.getMainLooper())

    fun start(context: Context) = main.post {
        stop(context)
        val uri = RingtoneManager.getActualDefaultRingtoneUri(context, RingtoneManager.TYPE_ALARM)
            ?: RingtoneManager.getDefaultUri(RingtoneManager.TYPE_RINGTONE)
        ringtone = RingtoneManager.getRingtone(context, uri)?.apply {
            audioAttributes = AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_ALARM).build()
            isLooping = true
            play()
        }
        val manager = context.getSystemService(NotificationManager::class.java)
        manager.createNotificationChannel(NotificationChannel(CHANNEL, "Ring my phone", NotificationManager.IMPORTANCE_HIGH))
        val stopIntent = PendingIntent.getService(context, 1,
            Intent(context, LinkService::class.java).setAction(LinkService.STOP_RING), PendingIntent.FLAG_IMMUTABLE)
        manager.notify(NOTIFICATION, NotificationCompat.Builder(context, CHANNEL)
            .setSmallIcon(R.drawable.ic_link).setContentTitle("Your PC is ringing this phone")
            .setContentIntent(stopIntent).addAction(0, "Stop", stopIntent).setOngoing(true).build())
        main.postDelayed({ stop(context) }, 30_000)
    }

    fun stop(context: Context) {
        main.removeCallbacksAndMessages(null)
        ringtone?.stop()
        ringtone = null
        context.getSystemService(NotificationManager::class.java).cancel(NOTIFICATION)
    }
}
