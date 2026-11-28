package io.github.realink

import android.Manifest
import android.app.NotificationChannel
import android.app.NotificationManager
import android.content.ClipData
import android.content.ClipboardManager
import android.content.ContentUris
import android.content.ContentValues
import android.content.Context
import android.content.pm.PackageManager
import android.database.ContentObserver
import android.graphics.Bitmap
import android.net.Uri
import android.os.Build
import android.os.Handler
import android.os.HandlerThread
import android.os.Looper
import android.provider.MediaStore
import android.provider.OpenableColumns
import android.util.Base64
import android.util.Size
import androidx.core.app.NotificationCompat
import org.json.JSONArray
import org.json.JSONObject
import java.io.ByteArrayOutputStream
import java.io.OutputStream
import java.security.SecureRandom

/** Photos, files and clipboard for the PC. Called on the link thread. */
class PhoneFiles(private val context: Context) {
    companion object {
        const val MAX_FULL = 11 * 1024 * 1024  // base64 of this still fits a 16 MiB frame
        val PHOTO_PERMISSION = if (Build.VERSION.SDK_INT >= 33) Manifest.permission.READ_MEDIA_IMAGES
                               else Manifest.permission.READ_EXTERNAL_STORAGE
        fun photosAllowed(context: Context) =
            context.checkSelfPermission(PHOTO_PERMISSION) == PackageManager.PERMISSION_GRANTED

        /** Send content the user shared from another app. Blocks: call it off the UI thread. */
        fun sendUri(context: Context, uri: Uri) {
            val resolver = context.contentResolver
            var name = "file"
            var size = -1L
            resolver.query(uri, arrayOf(OpenableColumns.DISPLAY_NAME, OpenableColumns.SIZE), null, null, null)?.use { c ->
                if (c.moveToFirst()) {
                    name = c.getString(0) ?: name
                    if (!c.isNull(1)) size = c.getLong(1)
                }
            }
            val bytes = if (size < 0) resolver.openInputStream(uri)?.use { it.readBytes() } else null
            if (bytes != null) size = bytes.size.toLong()
            val id = ByteArray(8).also { SecureRandom().nextBytes(it) }.joinToString("") { "%02x".format(it) }
            Bridge.sendNow(msg("file.begin", "id" to id, "name" to Transfers.safeName(name), "size" to size))
            val input = bytes?.inputStream() ?: resolver.openInputStream(uri) ?: return
            input.use {
                val buffer = ByteArray(Transfers.CHUNK)
                while (true) {
                    val n = it.read(buffer)
                    if (n < 0) break
                    Bridge.sendNow(msg("file.chunk", "id" to id, "data" to Base64.encodeToString(buffer, 0, n, Base64.NO_WRAP)))
                }
            }
            Bridge.sendNow(msg("file.end", "id" to id))
        }
    }

    private val resolver = context.contentResolver
    private val incoming = HashMap<String, Triple<Uri, OutputStream, Transfers.Progress>>()

    private var shots: ContentObserver? = null
    private var lastShot = 0L
    private val shotThread by lazy { HandlerThread("realink-shots").apply { start() } }

    /** Tell the PC about each new screenshot the moment MediaStore has it. */
    fun watchScreenshots() {
        if (shots != null || !photosAllowed(context)) return
        lastShot = newestImage()
        shots = object : ContentObserver(Handler(shotThread.looper)) {
            override fun onChange(selfChange: Boolean) = try { newScreenshots() } catch (e: Exception) {}
        }.also { resolver.registerContentObserver(MediaStore.Images.Media.EXTERNAL_CONTENT_URI, true, it) }
    }

    fun stopWatching() {
        shots?.let(resolver::unregisterContentObserver)
        shots = null
    }

    private fun newestImage(): Long = resolver.query(MediaStore.Images.Media.EXTERNAL_CONTENT_URI,
        arrayOf(MediaStore.Images.Media._ID), null, null, "${MediaStore.Images.Media._ID} DESC")
        ?.use { if (it.moveToFirst()) it.getLong(0) else 0L } ?: 0L

    // shortcut: an image still being written when a later one lands is skipped; fine for screenshots, which come one at a time
    private fun newScreenshots() {
        resolver.query(MediaStore.Images.Media.EXTERNAL_CONTENT_URI,
            arrayOf(MediaStore.Images.Media._ID, MediaStore.Images.Media.DISPLAY_NAME,
                MediaStore.Images.Media.RELATIVE_PATH, MediaStore.Images.Media.DATE_ADDED),
            "${MediaStore.Images.Media._ID} > ?", arrayOf(lastShot.toString()), "${MediaStore.Images.Media._ID} ASC")?.use { c ->
            while (c.moveToNext()) {
                val id = c.getLong(0)
                lastShot = maxOf(lastShot, id)
                if (Transfers.isScreenshot(c.getString(2), c.getString(1))) {
                    Bridge.send(msg("photo.new", "id" to id, "name" to (c.getString(1) ?: "Screenshot"),
                        "date" to c.getLong(3) * 1000))
                }
            }
        }
    }

    fun photos(count: Int): JSONObject {
        val items = JSONArray()
        if (photosAllowed(context)) {
            resolver.query(MediaStore.Images.Media.EXTERNAL_CONTENT_URI,
                arrayOf(MediaStore.Images.Media._ID, MediaStore.Images.Media.DISPLAY_NAME, MediaStore.Images.Media.DATE_ADDED,
                    MediaStore.Images.Media.SIZE, MediaStore.Images.Media.MIME_TYPE),
                null, null, "${MediaStore.Images.Media.DATE_ADDED} DESC")?.use { c ->
                while (c.moveToNext() && items.length() < count.coerceIn(1, 200)) {
                    items.put(JSONObject().put("id", c.getLong(0)).put("name", c.getString(1) ?: "photo")
                        .put("date", c.getLong(2) * 1000).put("size", c.getLong(3)).put("mime", c.getString(4) ?: ""))
                }
            }
        }
        return msg("photos", "items" to items)
    }

    private fun photoUri(id: Long) = ContentUris.withAppendedId(MediaStore.Images.Media.EXTERNAL_CONTENT_URI, id)

    fun thumb(id: Long): JSONObject = try {
        val bitmap = resolver.loadThumbnail(photoUri(id), Size(320, 320), null)
        val out = ByteArrayOutputStream()
        bitmap.compress(Bitmap.CompressFormat.JPEG, 85, out)
        msg("photo.thumb", "id" to id, "data" to Base64.encodeToString(out.toByteArray(), Base64.NO_WRAP))
    } catch (e: Exception) {
        msg("photo.thumb", "id" to id, "error" to "no thumbnail")
    }

    fun full(id: Long): JSONObject = try {
        val bytes = resolver.openInputStream(photoUri(id))!!.use { input ->
            val out = ByteArrayOutputStream()
            val buffer = ByteArray(65536)
            while (true) {
                val n = input.read(buffer)
                if (n < 0) break
                out.write(buffer, 0, n)
                if (out.size() > MAX_FULL) throw IllegalStateException("too large to show on the PC")
            }
            out.toByteArray()
        }
        msg("photo.full", "id" to id, "data" to Base64.encodeToString(bytes, Base64.NO_WRAP))
    } catch (e: Exception) {
        msg("photo.full", "id" to id, "error" to (e.message ?: "could not read the photo"))
    }

    fun fileBegin(id: String, name: String, size: Long) {
        if (size < 0) return
        val values = ContentValues().apply {
            put(MediaStore.Downloads.DISPLAY_NAME, Transfers.safeName(name))
            put(MediaStore.Downloads.IS_PENDING, 1)
        }
        val uri = resolver.insert(MediaStore.Downloads.EXTERNAL_CONTENT_URI, values) ?: return
        val out = resolver.openOutputStream(uri) ?: run { resolver.delete(uri, null, null); return }
        incoming[id] = Triple(uri, out, Transfers.Progress(size))
    }

    fun fileChunk(id: String, data: String) {
        val (uri, out, progress) = incoming[id] ?: return
        val bytes = try { Base64.decode(data, Base64.DEFAULT) } catch (e: IllegalArgumentException) { null }
        if (bytes == null || !progress.add(bytes.size)) {
            fail(id)
            return
        }
        out.write(bytes)
    }

    fun fileEnd(id: String) {
        val (uri, out, progress) = incoming.remove(id) ?: return
        out.close()
        if (!progress.complete) {
            resolver.delete(uri, null, null)
            return
        }
        resolver.update(uri, ContentValues().apply { put(MediaStore.Downloads.IS_PENDING, 0) }, null, null)
        val name = resolver.query(uri, arrayOf(MediaStore.Downloads.DISPLAY_NAME), null, null, null)?.use {
            if (it.moveToFirst()) it.getString(0) else null
        } ?: "a file"
        notifyReceived(name)
    }

    private fun fail(id: String) {
        val (uri, out, _) = incoming.remove(id) ?: return
        out.close()
        resolver.delete(uri, null, null)
    }

    fun clipboard(text: String) = Handler(Looper.getMainLooper()).post {
        context.getSystemService(ClipboardManager::class.java)
            .setPrimaryClip(ClipData.newPlainText("From your PC", text))
    }

    private fun notifyReceived(name: String) {
        val manager = context.getSystemService(NotificationManager::class.java)
        manager.createNotificationChannel(NotificationChannel("files", "Files from your PC", NotificationManager.IMPORTANCE_DEFAULT))
        manager.notify(name.hashCode(), NotificationCompat.Builder(context, "files").setSmallIcon(R.drawable.ic_link)
            .setContentTitle("Received from your PC").setContentText("$name is in Downloads").setAutoCancel(true).build())
    }
}
