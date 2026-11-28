package io.github.realink

import android.Manifest
import android.content.Intent
import android.content.pm.PackageManager
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.os.PowerManager
import android.provider.Settings
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.animation.AnimatedContent
import androidx.compose.animation.core.Spring
import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.animation.core.spring
import androidx.compose.animation.core.snap
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.animation.scaleIn
import androidx.compose.animation.togetherWith
import androidx.compose.foundation.background
import androidx.compose.foundation.interaction.MutableInteractionSource
import androidx.compose.foundation.interaction.collectIsPressedAsState
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.scale
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.lifecycle.compose.LocalLifecycleOwner
import com.journeyapps.barcodescanner.ScanContract
import com.journeyapps.barcodescanner.ScanOptions
import kotlin.concurrent.thread
import kotlin.math.PI

/** apple-design: critically damped spring with a 0.35 s response; fades only when motion is reduced. */
private fun response(seconds: Float) = ((2 * PI / seconds) * (2 * PI / seconds)).toFloat()

class MainActivity : ComponentActivity() {
    private lateinit var store: Store
    private var message by mutableStateOf<String?>(null)
    private var busy by mutableStateOf(false)

    private val scan = registerForActivityResult(ScanContract()) { result ->
        val offer = result.contents?.let(::parseOffer)
        if (result.contents != null && offer == null) message = "That is not a REA Link pairing code."
        if (offer != null) {
            busy = true
            thread {
                val error = pair(store, offer)
                runOnUiThread {
                    busy = false
                    message = error
                    if (error == null) LinkService.start(this)
                }
            }
        }
    }

    private val notifications = registerForActivityResult(ActivityResultContracts.RequestPermission()) {}
    private val phoneData = registerForActivityResult(ActivityResultContracts.RequestMultiplePermissions()) {
        if (store.paired) LinkService.start(this)  // pick up the new permissions
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        store = Store(this)
        enableEdgeToEdge()
        if (store.paired) LinkService.start(this)
        val reduceMotion = Settings.Global.getFloat(contentResolver, Settings.Global.ANIMATOR_DURATION_SCALE, 1f) == 0f
        setContent {
            MaterialTheme(colorScheme = if (androidx.compose.foundation.isSystemInDarkTheme()) darkColorScheme() else lightColorScheme()) {
                Surface(Modifier.fillMaxSize()) {
                    val status by LinkState.status.collectAsState()
                    Screen(status, reduceMotion)
                }
            }
        }
    }

    private fun startScan() {
        message = null
        scan.launch(ScanOptions().setDesiredBarcodeFormats(ScanOptions.QR_CODE)
            .setPrompt("Scan the code shown by REA Link on your PC").setBeepEnabled(false)
            .setOrientationLocked(false))
    }

    @Composable
    private fun Screen(status: LinkStatus, reduceMotion: Boolean) {
        val paired = store.paired && status != LinkStatus.Unpaired
        AnimatedContent(
            targetState = paired,
            transitionSpec = {
                if (reduceMotion) fadeIn() togetherWith fadeOut()
                else (fadeIn(spring(1f, response(0.35f))) + scaleIn(spring(1f, response(0.35f)), 0.96f)) togetherWith
                    fadeOut(spring(1f, response(0.3f)))
            },
            label = "screen",
        ) { isPaired ->
            Column(Modifier.fillMaxSize().safeDrawingPadding().padding(24.dp), verticalArrangement = Arrangement.spacedBy(16.dp)) {
                Text("REA Link", fontSize = 34.sp, fontWeight = FontWeight.Bold, letterSpacing = (-0.5).sp)
                if (isPaired) Paired(status, reduceMotion) else Unpaired(reduceMotion)
                message?.let { Text(it, color = MaterialTheme.colorScheme.error) }
            }
        }
    }

    @Composable
    private fun Unpaired(reduceMotion: Boolean) {
        Text("Use this phone from your Linux PC: notifications, messages, calls, photos and the phone screen.",
            style = MaterialTheme.typography.bodyLarge)
        Text("On the PC open REA Link, then Settings › My Devices › Pair.",
            style = MaterialTheme.typography.bodyMedium, color = MaterialTheme.colorScheme.onSurfaceVariant)
        Spacer(Modifier.height(8.dp))
        PressButton(if (busy) "Pairing…" else "Scan pairing code", enabled = !busy, reduceMotion = reduceMotion, onClick = ::startScan)
    }

    @Composable
    private fun ColumnScope.Paired(status: LinkStatus, reduceMotion: Boolean) {
        val (dot, text) = when (status) {
            is LinkStatus.Connected -> Color(0xFF2FB457) to "Connected to ${status.pc}"
            LinkStatus.WrongPc -> MaterialTheme.colorScheme.error to "A different PC answered at the saved address"
            else -> Color(0xFFE8A33D) to "Looking for ${store.pcName} on this Wi-Fi"
        }
        Row(Modifier.clip(RoundedCornerShape(16.dp)).background(MaterialTheme.colorScheme.surfaceVariant)
            .fillMaxWidth().padding(16.dp), verticalAlignment = Alignment.CenterVertically) {
            Box(Modifier.size(10.dp).clip(CircleShape).background(dot))
            Spacer(Modifier.width(12.dp))
            Text(text, style = MaterialTheme.typography.titleMedium)
        }
        Checklist()
        Spacer(Modifier.weight(1f))
        var confirm by remember { mutableStateOf(false) }
        TextButton(onClick = { confirm = true }) { Text("Unpair") }
        if (confirm) AlertDialog(
            onDismissRequest = { confirm = false },
            title = { Text("Unpair from ${store.pcName}?") },
            text = { Text("You will need to scan a new code to connect again.") },
            confirmButton = { TextButton(onClick = {
                confirm = false
                store.forget()
                stopService(Intent(this@MainActivity, LinkService::class.java))
                LinkState.status.value = LinkStatus.Unpaired
            }) { Text("Unpair") } },
            dismissButton = { TextButton(onClick = { confirm = false }) { Text("Cancel") } },
        )
    }

    /** Live ticks: re-read when the user comes back from a settings screen. */
    @Composable
    private fun Checklist() {
        val context = LocalContext.current
        var tick by remember { mutableIntStateOf(0) }
        val lifecycle = LocalLifecycleOwner.current.lifecycle
        DisposableEffect(lifecycle) {
            val observer = androidx.lifecycle.LifecycleEventObserver { _, event ->
                if (event == androidx.lifecycle.Lifecycle.Event.ON_RESUME) tick++
            }
            lifecycle.addObserver(observer)
            onDispose { lifecycle.removeObserver(observer) }
        }
        key(tick) {
            val notify = Build.VERSION.SDK_INT < 33 ||
                context.checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) == PackageManager.PERMISSION_GRANTED
            val battery = getSystemService(PowerManager::class.java).isIgnoringBatteryOptimizations(packageName)
            Text("Allow on this phone", style = MaterialTheme.typography.titleMedium)
            Permission("Notifications", "So the PC can ring this phone and show status", notify) {
                if (Build.VERSION.SDK_INT >= 33) notifications.launch(Manifest.permission.POST_NOTIFICATIONS)
            }
            Permission("Phone notifications on the PC",
                "If the switch is grey: Settings › Apps › REA Link › ⋮ › Allow restricted settings",
                NotificationBridge.granted(context)) {
                startActivity(Intent(Settings.ACTION_NOTIFICATION_LISTENER_SETTINGS))
            }
            Permission("Messages, contacts and calls", "SMS, contacts, call history and mobile signal",
                PhoneData.granted(context)) {
                phoneData.launch(PhoneData.PERMISSIONS)
            }
            Permission("Photos", "Show your recent photos on the PC", PhoneFiles.photosAllowed(context)) {
                phoneData.launch(arrayOf(PhoneFiles.PHOTO_PERMISSION))
            }
            Permission("Silent mode from the PC", "Needed to switch the phone to silent",
                PhoneStatus.dndAllowed(context)) {
                startActivity(Intent(Settings.ACTION_NOTIFICATION_POLICY_ACCESS_SETTINGS))
            }
            Permission("Run in the background", "Stay connected when the screen is off", battery) {
                @Suppress("BatteryLife")
                startActivity(Intent(Settings.ACTION_REQUEST_IGNORE_BATTERY_OPTIMIZATIONS, Uri.parse("package:$packageName")))
            }
        }
    }

    @Composable
    private fun Permission(title: String, detail: String, granted: Boolean, ask: () -> Unit) {
        Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
            Column(Modifier.weight(1f)) {
                Text(title, style = MaterialTheme.typography.bodyLarge)
                Text(detail, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
            }
            if (granted) Text("✓ Allowed", color = Color(0xFF2FB457)) else OutlinedButton(onClick = ask) { Text("Allow") }
        }
    }

    /** Feedback on touch-down, scaled with a critically damped spring. */
    @Composable
    private fun PressButton(text: String, enabled: Boolean, reduceMotion: Boolean, onClick: () -> Unit) {
        val source = remember { MutableInteractionSource() }
        val pressed by source.collectIsPressedAsState()
        val scale by animateFloatAsState(if (pressed) 0.97f else 1f,
            if (reduceMotion) snap() else spring(dampingRatio = Spring.DampingRatioNoBouncy, stiffness = response(0.3f)),
            label = "press")
        Button(onClick, Modifier.fillMaxWidth().height(52.dp).scale(scale), enabled = enabled, interactionSource = source) {
            Text(text, fontSize = 17.sp)
        }
    }
}
