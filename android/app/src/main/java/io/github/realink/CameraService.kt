package io.github.realink

import android.Manifest
import android.app.Activity
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.content.pm.ServiceInfo
import android.hardware.camera2.CameraCaptureSession
import android.hardware.camera2.CameraCharacteristics
import android.hardware.camera2.CameraDevice
import android.hardware.camera2.CameraManager
import android.hardware.camera2.CaptureRequest
import android.media.MediaCodec
import android.os.Bundle
import android.os.Handler
import android.os.HandlerThread
import android.os.IBinder
import android.os.Looper
import android.util.Range
import androidx.core.app.NotificationCompat
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit

/** The phone's camera as the PC's webcam: Camera2 into an H.264 encoder, on the video connection with kind camera. */
class CameraService : Service() {
    companion object {
        private const val CHANNEL = "camera"
        private const val NOTIFICATION = 5
        private const val ASK = 6
        const val STOP = "io.github.realink.CAMERA_STOP"

        /** Android lets only a foreground app start the camera: open CameraActivity, or post a notification to tap. */
        fun ask(context: Context, facing: String, max: Int, fps: Int) {
            val open = Intent(context, CameraActivity::class.java).putExtra("facing", facing).putExtra("max", max)
                .putExtra("fps", fps).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
            val nm = context.getSystemService(NotificationManager::class.java)
            nm.createNotificationChannel(NotificationChannel(CHANNEL, "Webcam", NotificationManager.IMPORTANCE_HIGH))
            val tap = PendingIntent.getActivity(context, ASK, open, PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT)
            nm.notify(ASK, NotificationCompat.Builder(context, CHANNEL).setSmallIcon(R.drawable.ic_link)
                .setContentTitle("Your PC wants to use this camera").setContentText("Tap to start")
                .setContentIntent(tap).setAutoCancel(true).setTimeoutAfter(60_000).build())
            try { context.startActivity(open) } catch (e: Exception) {}
        }

        fun cancelAsk(context: Context) = context.getSystemService(NotificationManager::class.java).cancel(ASK)

        fun stop(context: Context) = context.startService(Intent(context, CameraService::class.java).setAction(STOP))
    }

    @Volatile private var running = false
    private var wifi: android.net.wifi.WifiManager.WifiLock? = null
    @Volatile private var why = "ended"  // sent to the PC so a stop can be explained without a cable
    private var told = false
    private var camera: CameraDevice? = null
    private var codec: MediaCodec? = null
    private var link: Link? = null
    private val cameraThread = HandlerThread("realink-camera").apply { start() }

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        if (intent?.action == STOP) {
            told = true
            stopSelf()
            return START_NOT_STICKY
        }
        if (running || intent == null) return START_NOT_STICKY
        val stop = PendingIntent.getService(this, 0, Intent(this, CameraService::class.java).setAction(STOP),
            PendingIntent.FLAG_IMMUTABLE)
        startForeground(NOTIFICATION, NotificationCompat.Builder(this, CHANNEL).setSmallIcon(R.drawable.ic_link)
            .setContentTitle("Your PC is using this camera").setOngoing(true).setSilent(true)
            .addAction(0, "Stop", stop).build(), ServiceInfo.FOREGROUND_SERVICE_TYPE_CAMERA)
        running = true
        wifi = lowLatencyWifi(this)
        val facing = intent.getStringExtra("facing") ?: "back"
        val max = intent.getIntExtra("max", 1280).coerceIn(320, 1920)
        val fps = intent.getIntExtra("fps", 30).coerceIn(10, 30)
        Thread({ stream(facing, max, fps) }, "realink-webcam").start()
        return START_NOT_STICKY
    }

    @Suppress("DEPRECATION")  // createCaptureSession(List, ...) is the API 29 form
    private fun stream(facing: String, max: Int, fps: Int) {
        try {
            val store = Store(this)
            val (host, port) = Bridge.pc ?: throw IllegalStateException("not connected")
            val manager = getSystemService(CameraManager::class.java)
            val want = if (facing == "front") CameraCharacteristics.LENS_FACING_FRONT else CameraCharacteristics.LENS_FACING_BACK
            val id = manager.cameraIdList.firstOrNull {
                manager.getCameraCharacteristics(it).get(CameraCharacteristics.LENS_FACING) == want
            } ?: manager.cameraIdList.first()
            val map = manager.getCameraCharacteristics(id).get(CameraCharacteristics.SCALER_STREAM_CONFIGURATION_MAP)!!
            val (width, height) = Mirror.cameraSize(map.getOutputSizes(MediaCodec::class.java).map { it.width to it.height }, max)
                ?: (1280 to 720)

            val opened = Link(openPinned(host, port, store.fingerprint ?: return, sendBuffer = 128 * 1024))
            link = opened
            opened.send(msg("video.hello", "token" to store.token, "id" to store.phoneId,
                "width" to width, "height" to height, "kind" to "camera"))
            if (opened.receive().optString("type") != "video.ok") return

            val encoder = h264Encoder(width, height, fps, repeatStill = false, bitrate = 3_000_000)
            codec = encoder
            val surface = encoder.createInputSurface()
            encoder.start()

            val handler = Handler(cameraThread.looper)
            val ready = CountDownLatch(1)
            manager.openCamera(id, object : CameraDevice.StateCallback() {
                override fun onOpened(device: CameraDevice) { camera = device; ready.countDown() }
                override fun onDisconnected(device: CameraDevice) {
                    why = "disconnected"  // Android gave the camera to another app or took it away
                    device.close(); running = false; ready.countDown()
                }
                override fun onError(device: CameraDevice, error: Int) {
                    why = "error $error"
                    device.close(); running = false; ready.countDown()
                }
            }, handler)
            if (!ready.await(10, TimeUnit.SECONDS)) return
            val device = camera ?: return
            device.createCaptureSession(listOf(surface), object : CameraCaptureSession.StateCallback() {
                override fun onConfigured(session: CameraCaptureSession) {
                    val request = device.createCaptureRequest(CameraDevice.TEMPLATE_RECORD).apply {
                        addTarget(surface)
                        set(CaptureRequest.CONTROL_AE_TARGET_FPS_RANGE, Range(fps, fps))
                    }.build()
                    try { session.setRepeatingRequest(request, null, handler) } catch (e: Exception) { running = false }
                }
                override fun onConfigureFailed(session: CameraCaptureSession) { why = "configure failed"; running = false }
            }, handler)
            pumpVideo(encoder, opened, 3_000_000) { running }
        } catch (e: SecurityException) {
            Bridge.send(msg("camera.stopped", "reason" to "permission"))
            told = true
        } catch (e: Exception) {
            if (running) why = e.javaClass.simpleName
            android.util.Log.w("PhoneDesk", "camera ended", e)
        } finally {
            Handler(Looper.getMainLooper()).post { stopSelf() }
        }
    }

    override fun onDestroy() {
        running = false
        try { wifi?.release() } catch (e: Exception) {}
        if (!told) Bridge.send(msg("camera.stopped", "reason" to why))
        try { camera?.close() } catch (e: Exception) {}
        link?.close()
        try { codec?.stop() } catch (e: Exception) {}
        try { codec?.release() } catch (e: Exception) {}
        cameraThread.quitSafely()
        super.onDestroy()
    }
}

/** Brings the app to the front so Android lets the camera start; asks for the camera permission the first time. */
class CameraActivity : Activity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        CameraService.cancelAsk(this)
        if (checkSelfPermission(Manifest.permission.CAMERA) == PackageManager.PERMISSION_GRANTED) start()
        else requestPermissions(arrayOf(Manifest.permission.CAMERA), 1)
    }

    override fun onRequestPermissionsResult(requestCode: Int, permissions: Array<out String>, grantResults: IntArray) {
        super.onRequestPermissionsResult(requestCode, permissions, grantResults)
        if (grantResults.firstOrNull() == PackageManager.PERMISSION_GRANTED) start()
        else {
            Bridge.send(msg("camera.stopped", "reason" to "permission"))
            finish()
        }
    }

    private fun start() {
        startForegroundService(Intent(this, CameraService::class.java).putExtras(intent))
        setResult(Activity.RESULT_OK)
        finish()
    }
}
