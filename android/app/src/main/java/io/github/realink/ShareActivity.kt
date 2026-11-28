package io.github.realink

import android.app.Activity
import android.content.Intent
import android.net.Uri
import android.os.Bundle
import android.widget.Toast
import kotlin.concurrent.thread

/** "PhoneDesk" in the phone's Share menu: files go to the PC, text goes to the PC clipboard. */
class ShareActivity : Activity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        if (Bridge.link == null) {
            Toast.makeText(this, "Not connected to your PC", Toast.LENGTH_SHORT).show()
            finish()
            return
        }
        val text = intent.getStringExtra(Intent.EXTRA_TEXT)
        @Suppress("DEPRECATION")
        val uris: List<Uri> = when (intent.action) {
            Intent.ACTION_SEND_MULTIPLE -> intent.getParcelableArrayListExtra(Intent.EXTRA_STREAM) ?: emptyList()
            else -> listOfNotNull(intent.getParcelableExtra(Intent.EXTRA_STREAM))
        }
        val app = applicationContext
        if (uris.isEmpty() && text != null) {
            Bridge.send(msg("clipboard", "text" to text.take(1024 * 1024)))
            Toast.makeText(this, "Copied to your PC", Toast.LENGTH_SHORT).show()
        } else if (uris.isNotEmpty()) {
            Toast.makeText(this, "Sending to your PC…", Toast.LENGTH_SHORT).show()
            thread { uris.forEach { runCatching { PhoneFiles.sendUri(app, it) } } }
        }
        finish()
    }
}
