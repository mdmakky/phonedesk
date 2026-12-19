package io.github.realink

import android.accessibilityservice.AccessibilityService
import android.accessibilityservice.GestureDescription
import android.content.ComponentName
import android.content.Context
import android.graphics.Path
import android.hardware.display.DisplayManager
import android.os.Build
import android.os.Bundle
import android.provider.Settings
import android.util.DisplayMetrics
import android.view.Display
import android.view.accessibility.AccessibilityEvent
import android.view.accessibility.AccessibilityNodeInfo
import org.json.JSONObject

/** Performs the PC's clicks, swipes, keys and typing on this phone. Reads nothing on its own. */
class RealinkAccessibility : AccessibilityService() {
    companion object {
        @Volatile var instance: RealinkAccessibility? = null

        fun granted(context: Context): Boolean {
            val me = ComponentName(context, RealinkAccessibility::class.java).flattenToString()
            val on = Settings.Secure.getString(context.contentResolver, Settings.Secure.ENABLED_ACCESSIBILITY_SERVICES) ?: ""
            return on.split(':').any { it.equals(me, ignoreCase = true) }
        }
    }

    override fun onServiceConnected() { instance = this }
    override fun onDestroy() { instance = null; super.onDestroy() }
    override fun onAccessibilityEvent(event: AccessibilityEvent?) {}
    override fun onInterrupt() {}

    fun handle(m: JSONObject) {
        val metrics = DisplayMetrics()
        @Suppress("DEPRECATION")
        getSystemService(DisplayManager::class.java).getDisplay(Display.DEFAULT_DISPLAY).getRealMetrics(metrics)
        fun x(key: String) = Mirror.pixel(m.optDouble(key, 0.5), metrics.widthPixels)
        fun y(key: String) = Mirror.pixel(m.optDouble(key, 0.5), metrics.heightPixels)
        when (m.optString("type")) {
            "input.tap" -> stroke(Path().apply { moveTo(x("x"), y("y")) }, 60)
            "input.long" -> stroke(Path().apply { moveTo(x("x"), y("y")) }, 700)
            "input.swipe" -> stroke(Path().apply { moveTo(x("x1"), y("y1")); lineTo(x("x2"), y("y2")) },
                m.optLong("ms", 250).coerceIn(1, 5000))
            "input.key" -> key(m.optString("key"))
            "input.text" -> edit { it + m.optString("text").take(1000) }
        }
    }

    private fun stroke(path: Path, ms: Long) {
        dispatchGesture(GestureDescription.Builder().addStroke(GestureDescription.StrokeDescription(path, 0, ms)).build(),
            null, null)
    }

    private fun key(name: String) {
        when (name) {
            "back" -> performGlobalAction(GLOBAL_ACTION_BACK)
            "home" -> performGlobalAction(GLOBAL_ACTION_HOME)
            "recents" -> performGlobalAction(GLOBAL_ACTION_RECENTS)
            "notifications" -> performGlobalAction(GLOBAL_ACTION_NOTIFICATIONS)
            "quick_settings" -> performGlobalAction(GLOBAL_ACTION_QUICK_SETTINGS)
            "backspace" -> edit { it.dropLast(1) }
            "enter" -> if (Build.VERSION.SDK_INT >= 30) {
                findFocus(AccessibilityNodeInfo.FOCUS_INPUT)
                    ?.performAction(AccessibilityNodeInfo.AccessibilityAction.ACTION_IME_ENTER.id)
            }
        }
    }

    /** shortcut: edits at the end of the focused field, not at its cursor; use selection ranges if people ask */
    private fun edit(change: (String) -> String) {
        val node = findFocus(AccessibilityNodeInfo.FOCUS_INPUT) ?: return
        if (!node.isEditable) return
        val now = if (node.isShowingHintText) "" else node.text?.toString() ?: ""
        val args = Bundle().apply {
            putCharSequence(AccessibilityNodeInfo.ACTION_ARGUMENT_SET_TEXT_CHARSEQUENCE, change(now))
        }
        node.performAction(AccessibilityNodeInfo.ACTION_SET_TEXT, args)
    }
}
