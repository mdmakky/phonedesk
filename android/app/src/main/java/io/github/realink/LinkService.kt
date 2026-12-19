package io.github.realink

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.content.pm.ServiceInfo
import android.net.nsd.NsdManager
import android.net.nsd.NsdServiceInfo
import android.os.BatteryManager
import android.os.IBinder
import androidx.core.app.NotificationCompat
import java.io.IOException
import java.util.concurrent.CountDownLatch
import java.util.concurrent.Executors
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicReference

/** Keeps this phone connected to the paired PC while both are on the same Wi-Fi. */
class LinkService : Service() {
    companion object {
        const val STOP_RING = "io.github.realink.STOP_RING"
        private const val CHANNEL = "link"
        private const val NOTIFICATION = 1
        fun start(context: Context) =
            context.startForegroundService(Intent(context, LinkService::class.java))
    }

    @Volatile private var running = false
    @Volatile private var link: Link? = null
        set(value) { field = value; Bridge.link = value }
    @Volatile private var battery: Pair<Int, Boolean>? = null
    private val pinger = Executors.newSingleThreadScheduledExecutor()
    private lateinit var store: Store
    private lateinit var data: PhoneData
    private lateinit var files: PhoneFiles
    private lateinit var status: PhoneStatus

    private val batteryReceiver = object : BroadcastReceiver() {
        override fun onReceive(context: Context, intent: Intent) {
            val level = intent.getIntExtra(BatteryManager.EXTRA_LEVEL, -1)
            val scale = intent.getIntExtra(BatteryManager.EXTRA_SCALE, 100)
            if (level < 0 || scale <= 0) return
            val now = (level * 100 / scale) to (intent.getIntExtra(BatteryManager.EXTRA_PLUGGED, 0) != 0)
            if (now != battery) {
                battery = now
                sendBattery()
            }
        }
    }

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onCreate() {
        super.onCreate()
        store = Store(this)
        data = PhoneData(this)
        files = PhoneFiles(this)
        status = PhoneStatus(this)
        getSystemService(NotificationManager::class.java).createNotificationChannel(
            NotificationChannel(CHANNEL, "Connection to your PC", NotificationManager.IMPORTANCE_LOW))
        registerReceiver(batteryReceiver, IntentFilter(Intent.ACTION_BATTERY_CHANGED))
        pinger.scheduleWithFixedDelay({ quietly { link?.send(msg("ping")) } }, 30, 30, TimeUnit.SECONDS)
        // shortcut: polls every 3 s; switch to change callbacks if battery use shows up
        pinger.scheduleWithFixedDelay({ quietly { if (link != null) status.sendIfChanged() } }, 3, 3, TimeUnit.SECONDS)
    }

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        if (intent?.action == STOP_RING) {
            Ringer.stop(this)
            return START_STICKY
        }
        if (!store.paired) {
            LinkState.status.value = LinkStatus.Unpaired
            stopSelf()
            return START_NOT_STICKY
        }
        startForeground(NOTIFICATION, notification("Looking for ${store.pcName}"),
            ServiceInfo.FOREGROUND_SERVICE_TYPE_CONNECTED_DEVICE)
        if (!running) {
            running = true
            Thread(::loop, "realink-link").start()
        }
        data.watch()  // permissions may have just been granted
        files.watchScreenshots()
        return START_STICKY
    }

    override fun onDestroy() {
        running = false
        link?.close()
        pinger.shutdownNow()
        unregisterReceiver(batteryReceiver)
        Ringer.stop(this)
        data.stop()
        files.stopWatching()
        super.onDestroy()
    }

    private fun loop() {
        var wait = 2L
        var spotted: Pair<String, Int>? = null  // the PC announced itself while we were waiting
        while (running && store.paired) {
            LinkState.status.value = LinkStatus.Searching
            val fingerprint = store.fingerprint ?: break
            val found = spotted ?: discover(4)
            spotted = null
            val host = found?.first ?: store.host
            val port = found?.second ?: store.port
            if (host != null) {
                try {
                    val opened = Link(openPinned(host, port, fingerprint))
                    Bridge.pc = host to port
                    if (session(opened)) {
                        store.saveHost(host, port)
                        wait = 2L
                    }
                } catch (e: NotThePairedPc) {
                    LinkState.status.value = LinkStatus.WrongPc
                } catch (e: IOException) {
                    // PC asleep, off the network or app closed: try again later
                }
            }
            if (!running) break
            update("Looking for ${store.pcName}")
            // wait by listening: the moment the PC app starts and announces itself, connect
            spotted = discover(wait)
            wait = (wait * 2).coerceAtMost(60)
        }
    }

    /** Hello, then serve the PC until the connection drops. True if hello was accepted. */
    private fun session(opened: Link): Boolean {
        try {
            opened.send(msg("hello", "token" to store.token, "id" to store.phoneId,
                "name" to store.phoneName, "model" to android.os.Build.MODEL))
            val reply = opened.receive()
            if (reply.optString("type") != "hello.ok") {
                store.forget()  // the PC no longer knows this phone
                LinkState.status.value = LinkStatus.Unpaired
                return false
            }
            link = opened
            LinkState.status.value = LinkStatus.Connected(store.pcName)
            update("Connected to ${store.pcName}")
            sendBattery()
            opened.send(msg("notifications.access", "granted" to NotificationBridge.granted(this)))
            NotificationBridge.instance?.sendAll()
            data.watch()
            data.markNewest()  // the PC asks for conversations when it shows them
            status.sendIfChanged(force = true)
            sendWallpaper(opened)
            while (running) {
                val message = opened.receive()
                when (message.optString("type")) {
                    "ring" -> Ringer.start(this)
                    "ping" -> opened.send(msg("pong"))
                    "notification.dismiss" -> NotificationBridge.instance?.dismiss(message.optString("id"))
                    "notification.reply" -> NotificationBridge.instance?.reply(message.optString("id"), message.optString("text"))
                    "sms.conversations.request" -> opened.send(data.conversations())
                    "sms.thread.request" -> opened.send(data.thread(message.optLong("thread"), message.optInt("count", 50)))
                    "sms.send" -> {
                        val numbers = message.optJSONArray("numbers")
                        val list = (0 until (numbers?.length() ?: 0)).map { numbers!!.optString(it) }.filter { it.isNotBlank() }
                        opened.send(data.send(list, message.optString("text")))
                    }
                    "phonebook.request" -> opened.send(data.phonebook())
                    "photos.request" -> opened.send(files.photos(message.optInt("count", 100)))
                    "photo.thumb.request" -> opened.send(files.thumb(message.optLong("id")))
                    "photo.full.request" -> opened.send(files.full(message.optLong("id")))
                    "file.begin" -> files.fileBegin(message.optString("id"), message.optString("name"),
                        message.optLong("size", -1), message.optString("dir"))
                    "files.list" -> opened.send(files.listFolder(message.optString("path")))
                    "files.get" -> message.optString("path").let { path ->
                        val forId = message.optString("id")
                        kotlin.concurrent.thread { quietly { files.sendFile(path, forId) } }
                    }
                    "file.chunk" -> files.fileChunk(message.optString("id"), message.optString("data"))
                    "file.end" -> files.fileEnd(message.optString("id"))
                    "clipboard" -> files.clipboard(message.optString("text").take(1024 * 1024))
                    "dnd.set" -> status.setDnd(message.optBoolean("on"))
                    "ringer.set" -> message.optInt("mode", -1).takeIf { it in 0..2 }?.let(status::setRinger)
                    "media.action" -> status.media(message.optString("action"))
                    "media.seek" -> status.seek(message.optLong("ms", 0))
                    "volume.set" -> message.optInt("level", -1).takeIf { it >= 0 }?.let(status::setVolume)
                    "mirror.start" -> MirrorService.ask(this, message.optInt("max", 1280), message.optInt("fps", 30))
                    "mirror.stop" -> MirrorService.stop(this)
                    "camera.start" -> CameraService.ask(this, message.optString("facing", "back"),
                        message.optInt("max", 1280), message.optInt("fps", 30))
                    "camera.stop" -> CameraService.stop(this)
                    "input.tap", "input.long", "input.swipe", "input.key", "input.text", "input.touch" ->
                        RealinkAccessibility.instance?.handle(message)
                    "apps.request" -> opened.send(Apps.list(this))
                    "app.open" -> Apps.open(this, message.optString("package"))
                }
            }
            return true
        } catch (e: Exception) {
            return link === opened
        } finally {
            if (link === opened) link = null
            opened.close()
        }
    }

    /** The wallpaper's colours, which Android shares without any permission (the image itself needs one). */
    private fun sendWallpaper(link: Link) = quietly {
        val colours = android.app.WallpaperManager.getInstance(this)
            .getWallpaperColors(android.app.WallpaperManager.FLAG_SYSTEM) ?: return@quietly
        val list = listOfNotNull(colours.primaryColor, colours.secondaryColor, colours.tertiaryColor)
            .map { Shares.hex(it.toArgb()) }
        link.send(msg("wallpaper", "colors" to org.json.JSONArray(list)))
    }

    private fun sendBattery() {
        val (level, charging) = battery ?: return
        quietly { link?.send(msg("battery", "level" to level, "charging" to charging)) }
    }

    /** Find the PC on this Wi-Fi with mDNS; null after seconds without an answer. */
    private fun discover(seconds: Long): Pair<String, Int>? {
        val nsd = getSystemService(NsdManager::class.java)
        val result = AtomicReference<Pair<String, Int>?>()
        val done = CountDownLatch(1)
        val listener = object : NsdManager.DiscoveryListener {
            override fun onServiceFound(info: NsdServiceInfo) {
                @Suppress("DEPRECATION")
                nsd.resolveService(info, object : NsdManager.ResolveListener {
                    override fun onServiceResolved(resolved: NsdServiceInfo) {
                        @Suppress("DEPRECATION")
                        val address = resolved.host?.hostAddress ?: return
                        if (result.compareAndSet(null, address to resolved.port)) done.countDown()
                    }
                    override fun onResolveFailed(info: NsdServiceInfo, code: Int) {}
                })
            }
            override fun onDiscoveryStarted(type: String) {}
            override fun onDiscoveryStopped(type: String) {}
            override fun onServiceLost(info: NsdServiceInfo) {}
            override fun onStartDiscoveryFailed(type: String, code: Int) = done.countDown()
            override fun onStopDiscoveryFailed(type: String, code: Int) {}
        }
        quietly { nsd.discoverServices("_realink._tcp", NsdManager.PROTOCOL_DNS_SD, listener) }
        done.await(seconds, TimeUnit.SECONDS)
        quietly { nsd.stopServiceDiscovery(listener) }
        return result.get()
    }

    private fun notification(text: String): Notification {
        val open = PendingIntent.getActivity(this, 0, Intent(this, MainActivity::class.java),
            PendingIntent.FLAG_IMMUTABLE)
        return NotificationCompat.Builder(this, CHANNEL).setSmallIcon(R.drawable.ic_link)
            .setContentTitle("PhoneDesk").setContentText(text).setContentIntent(open)
            .setOngoing(true).setSilent(true).build()
    }

    private fun update(text: String) =
        getSystemService(NotificationManager::class.java).notify(NOTIFICATION, notification(text))

    private inline fun quietly(block: () -> Unit) = try { block() } catch (e: Exception) {}
}

class BootReceiver : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent) {
        if (intent.action == Intent.ACTION_BOOT_COMPLETED && Store(context).paired) LinkService.start(context)
    }
}
