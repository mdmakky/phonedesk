package io.github.realink

import android.app.Activity
import android.content.Intent
import android.media.projection.MediaProjectionManager
import android.os.Bundle

/** Shows Android's "start sharing" consent; nothing of its own. */
class MirrorActivity : Activity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        MirrorService.cancelAsk(this)
        if (savedInstanceState == null) {
            @Suppress("DEPRECATION")
            startActivityForResult(getSystemService(MediaProjectionManager::class.java).createScreenCaptureIntent(), 1)
        }
    }

    @Deprecated("plain Activity result is enough here")
    override fun onActivityResult(requestCode: Int, resultCode: Int, data: Intent?) {
        @Suppress("DEPRECATION") super.onActivityResult(requestCode, resultCode, data)
        if (resultCode == RESULT_OK && data != null) {
            MirrorService.start(this, resultCode, data, intent.getIntExtra("max", 1280), intent.getIntExtra("fps", 30))
        } else {
            Bridge.send(msg("mirror.stopped", "reason" to "declined"))
        }
        finish()
    }
}
