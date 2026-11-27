package io.github.realink

import android.content.Context
import android.os.Build
import android.provider.Settings
import java.util.UUID

/** What this phone remembers about the paired PC. App-private storage only. */
class Store(context: Context) {
    private val prefs = context.getSharedPreferences("link", Context.MODE_PRIVATE)
    private val resolver = context.contentResolver

    val phoneId: String
        get() = prefs.getString("phone_id", null) ?: UUID.randomUUID().toString().also {
            prefs.edit().putString("phone_id", it).apply()
        }

    val phoneName: String
        get() = Settings.Global.getString(resolver, Settings.Global.DEVICE_NAME) ?: Build.MODEL

    val token get() = prefs.getString("token", null)
    val fingerprint get() = prefs.getString("fingerprint", null)
    val host get() = prefs.getString("host", null)
    val port get() = prefs.getInt("port", 47820)
    val pcName get() = prefs.getString("pc_name", "PC") ?: "PC"
    val paired get() = token != null && fingerprint != null

    fun savePairing(offer: PairOffer, token: String) = prefs.edit()
        .putString("token", token).putString("fingerprint", offer.fingerprint)
        .putString("host", offer.host).putInt("port", offer.port).putString("pc_name", offer.name).apply()

    fun saveHost(host: String, port: Int) = prefs.edit().putString("host", host).putInt("port", port).apply()

    fun forget() = prefs.edit().remove("token").remove("fingerprint").remove("host").remove("pc_name").apply()
}
