package io.github.realink

import android.content.Context
import android.content.Intent
import android.graphics.Bitmap
import android.graphics.Canvas
import android.util.Base64
import org.json.JSONArray
import org.json.JSONObject
import java.io.ByteArrayOutputStream

/** The phone's launchable apps for the PC's Apps tab, and opening one. */
object Apps {
    private const val ICON = 96

    /** Launchable apps by when they were last used, newest first. Pure, so it runs in JVM tests. */
    fun recentPackages(lastUsed: Map<String, Long>, launchable: Set<String>, limit: Int = 8): List<String> =
        lastUsed.filter { (p, t) -> t > 0 && p in launchable }.entries.sortedByDescending { it.value }
            .take(limit).map { it.key }

    fun usageAllowed(context: Context): Boolean {
        val ops = context.getSystemService(android.app.AppOpsManager::class.java)
        return ops.unsafeCheckOpNoThrow(android.app.AppOpsManager.OPSTR_GET_USAGE_STATS,
            android.os.Process.myUid(), context.packageName) == android.app.AppOpsManager.MODE_ALLOWED
    }

    private fun recent(context: Context, launchable: Set<String>): JSONArray {
        if (!usageAllowed(context)) return JSONArray()
        val now = System.currentTimeMillis()
        val stats = context.getSystemService(android.app.usage.UsageStatsManager::class.java)
            .queryUsageStats(android.app.usage.UsageStatsManager.INTERVAL_DAILY, now - 3 * 86_400_000L, now)
        val lastUsed = stats.groupBy { it.packageName }.mapValues { (_, s) -> s.maxOf { it.lastTimeUsed } }
        return JSONArray(recentPackages(lastUsed, launchable))
    }

    fun list(context: Context): JSONObject {
        val pm = context.packageManager
        val launcher = Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_LAUNCHER)
        val items = JSONArray()
        pm.queryIntentActivities(launcher, 0)
            .distinctBy { it.activityInfo.packageName }
            .filter { it.activityInfo.packageName != context.packageName }
            .map { it to it.loadLabel(pm).toString() }
            .sortedBy { it.second.lowercase() }
            .forEach { (info, name) ->
                val icon = try { png(info.loadIcon(pm)) } catch (e: Exception) { null }
                items.put(JSONObject().put("package", info.activityInfo.packageName).put("name", name).put("icon", icon))
            }
        val launchable = (0 until items.length()).map { items.getJSONObject(it).getString("package") }.toSet()
        return msg("apps", "items" to items, "recent" to recent(context, launchable))
    }

    private fun png(drawable: android.graphics.drawable.Drawable): String {
        val bitmap = Bitmap.createBitmap(ICON, ICON, Bitmap.Config.ARGB_8888)
        drawable.setBounds(0, 0, ICON, ICON)
        drawable.draw(Canvas(bitmap))
        val out = ByteArrayOutputStream()
        bitmap.compress(Bitmap.CompressFormat.PNG, 100, out)
        return Base64.encodeToString(out.toByteArray(), Base64.NO_WRAP)
    }

    fun open(context: Context, packageName: String) {
        val launch = context.packageManager.getLaunchIntentForPackage(packageName) ?: return
        try { context.startActivity(launch.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)) } catch (e: Exception) {}
    }
}
