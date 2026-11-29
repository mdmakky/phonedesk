package io.github.realink

import android.app.Activity
import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.content.Context
import android.content.Intent
import android.content.pm.ServiceInfo
import android.hardware.display.DisplayManager
import android.hardware.display.VirtualDisplay
import android.media.MediaCodec
import android.media.MediaCodecInfo
import android.media.MediaFormat
import android.media.projection.MediaProjection
import android.media.projection.MediaProjectionManager
import android.os.Build
import android.os.Handler
import android.os.IBinder
import android.os.Looper
import android.util.DisplayMetrics
import android.view.Display
import androidx.core.app.NotificationCompat
import java.io.BufferedOutputStream

/** Encodes the screen to H.264 and streams it to the PC on a second pinned connection. */
class MirrorService : Service() {
    companion object {
        private const val CHANNEL = "mirror"
        private const val NOTIFICATION = 3
        private const val ASK = 4
        const val STOP = "io.github.realink.MIRROR_STOP"

        fun start(context: Context, code: Int, data: Intent, max: Int, fps: Int) = context.startForegroundService(
            Intent(context, MirrorService::class.java).putExtra("code", code).putExtra("data", data)
                .putExtra("max", max).putExtra("fps", fps))

        /** The PC asked: open Android's consent, or post a notification to tap when Android blocks that. */
        fun ask(context: Context, max: Int, fps: Int) {
            val consent = Intent(context, MirrorActivity::class.java).putExtra("max", max).putExtra("fps", fps)
                .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
            val nm = context.getSystemService(NotificationManager::class.java)
            nm.createNotificationChannel(NotificationChannel(CHANNEL, "Screen sharing", NotificationManager.IMPORTANCE_HIGH))
            val tap = PendingIntent.getActivity(context, ASK, consent, PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT)
            nm.notify(ASK, NotificationCompat.Builder(context, CHANNEL).setSmallIcon(R.drawable.ic_link)
                .setContentTitle("Your PC wants to show this screen").setContentText("Tap to choose")
                .setContentIntent(tap).setAutoCancel(true).setTimeoutAfter(60_000).build())
            try { context.startActivity(consent) } catch (e: Exception) {}  // allowed while control is on
        }

        fun cancelAsk(context: Context) = context.getSystemService(NotificationManager::class.java).cancel(ASK)

        fun stop(context: Context) = context.startService(Intent(context, MirrorService::class.java).setAction(STOP))
    }

    @Volatile private var running = false
    private var projection: MediaProjection? = null
    private var display: VirtualDisplay? = null
    private var codec: MediaCodec? = null
    private var link: Link? = null
    private var told = false

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        if (intent?.action == STOP) {
            told = true  // the PC asked for it
            stopSelf()
            return START_NOT_STICKY
        }
        if (running || intent == null) return START_NOT_STICKY
        startForeground(NOTIFICATION, notification(), ServiceInfo.FOREGROUND_SERVICE_TYPE_MEDIA_PROJECTION)
        val code = intent.getIntExtra("code", Activity.RESULT_CANCELED)
        @Suppress("DEPRECATION") val data = intent.getParcelableExtra<Intent>("data")
        val projection = data?.let { getSystemService(MediaProjectionManager::class.java).getMediaProjection(code, it) }
        if (projection == null) {
            stopSelf()
            return START_NOT_STICKY
        }
        this.projection = projection
        projection.registerCallback(object : MediaProjection.Callback() {
            override fun onStop() = stopSelf()  // the user ended it from the status bar
        }, Handler(Looper.getMainLooper()))
        running = true
        val max = intent.getIntExtra("max", 1280).coerceIn(320, 2400)
        val fps = intent.getIntExtra("fps", 30).coerceIn(5, 60)
        Thread({ stream(projection, max, fps) }, "realink-mirror").start()
        return START_NOT_STICKY
    }

    private fun stream(projection: MediaProjection, max: Int, fps: Int) {
        try {
            val store = Store(this)
            val (host, port) = Bridge.pc ?: throw IllegalStateException("not connected")
            val metrics = DisplayMetrics()
            @Suppress("DEPRECATION")
            getSystemService(DisplayManager::class.java).getDisplay(Display.DEFAULT_DISPLAY).getRealMetrics(metrics)
            val (width, height) = Mirror.scaled(metrics.widthPixels, metrics.heightPixels, max)

            val opened = Link(openPinned(host, port, store.fingerprint ?: return))
            link = opened
            opened.send(msg("video.hello", "token" to store.token, "id" to store.phoneId,
                "width" to width, "height" to height))
            if (opened.receive().optString("type") != "video.ok") return

            val encoder = h264Encoder(width, height, fps)
            codec = encoder
            val surface = encoder.createInputSurface()
            encoder.start()
            display = projection.createVirtualDisplay("PhoneDesk", width, height, metrics.densityDpi,
                DisplayManager.VIRTUAL_DISPLAY_FLAG_AUTO_MIRROR, surface, null, null)

            pumpVideo(encoder, opened) { running }
        } catch (e: Exception) {
            // PC closed the window, Wi-Fi dropped, or the encoder failed: end the same way
            android.util.Log.w("PhoneDesk", "screen sharing ended: ${e.javaClass.simpleName}: ${e.message}")
        } finally {
            Handler(Looper.getMainLooper()).post { stopSelf() }
        }
    }

    override fun onDestroy() {
        running = false
        if (!told) Bridge.send(msg("mirror.stopped", "reason" to "ended"))
        link?.close()
        try { display?.release() } catch (e: Exception) {}
        try { codec?.stop() } catch (e: Exception) {}
        try { codec?.release() } catch (e: Exception) {}
        try { projection?.stop() } catch (e: Exception) {}
        super.onDestroy()
    }

    private fun notification(): Notification {
        val stop = PendingIntent.getService(this, 0, Intent(this, MirrorService::class.java).setAction(STOP),
            PendingIntent.FLAG_IMMUTABLE)
        return NotificationCompat.Builder(this, CHANNEL).setSmallIcon(R.drawable.ic_link)
            .setContentTitle("Sharing this screen with your PC").setOngoing(true).setSilent(true)
            .addAction(0, "Stop", stop).build()
    }
}

/** Encoder output to the PC's video connection as packets, until running() is false. Shared by screen and camera. */
fun pumpVideo(encoder: MediaCodec, link: Link, running: () -> Boolean) {
    val out = BufferedOutputStream(link.output, 256 * 1024)
    val info = MediaCodec.BufferInfo()
    while (running()) {
        val index = encoder.dequeueOutputBuffer(info, 100_000)
        if (index < 0) continue
        val buffer = encoder.getOutputBuffer(index)
        if (buffer != null && info.size > 0) {
            val bytes = ByteArray(info.size)
            buffer.position(info.offset)
            buffer.get(bytes)
            var kind = 0
            if (info.flags and MediaCodec.BUFFER_FLAG_CODEC_CONFIG != 0) kind = kind or Mirror.CONFIG
            if (info.flags and MediaCodec.BUFFER_FLAG_KEY_FRAME != 0) kind = kind or Mirror.KEY
            out.write(Mirror.header(bytes.size, info.presentationTimeUs, kind))
            out.write(bytes)
            out.flush()
        }
        encoder.releaseOutputBuffer(index, false)
    }
}

/** An H.264 encoder fed from a Surface, as the PC's decoder expects it. repeatStill: resend the last frame
 *  on a still screen (mirroring); never for the camera, which delivers frames itself and whose repeated
 *  frames make Qualcomm encoders fail with OMX_ErrorHardware ("CVP metadata not available"). */
fun h264Encoder(width: Int, height: Int, fps: Int, repeatStill: Boolean = true): MediaCodec {
    val format = MediaFormat.createVideoFormat(MediaFormat.MIMETYPE_VIDEO_AVC, width, height).apply {
        setInteger(MediaFormat.KEY_COLOR_FORMAT, MediaCodecInfo.CodecCapabilities.COLOR_FormatSurface)
        setInteger(MediaFormat.KEY_BIT_RATE, 6_000_000)
        setInteger(MediaFormat.KEY_FRAME_RATE, fps)
        setInteger(MediaFormat.KEY_I_FRAME_INTERVAL, 2)
        // a still screen still sends frames, so the PC's idle timeout never fires
        if (repeatStill) setLong(MediaFormat.KEY_REPEAT_PREVIOUS_FRAME_AFTER, 100_000L)
    }
    return MediaCodec.createEncoderByType(MediaFormat.MIMETYPE_VIDEO_AVC).apply {
        configure(format, null, null, MediaCodec.CONFIGURE_FLAG_ENCODE)
    }
}
