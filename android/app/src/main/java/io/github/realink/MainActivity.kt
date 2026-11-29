package io.github.realink

import android.Manifest
import android.content.ClipboardManager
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
import androidx.compose.animation.animateContentSize
import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.animation.scaleIn
import androidx.compose.animation.togetherWith
import androidx.compose.foundation.background
import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.safeDrawingPadding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.SnackbarHost
import androidx.compose.material3.SnackbarHostState
import androidx.compose.material3.Text
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.hapticfeedback.HapticFeedbackType
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalHapticFeedback
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.LifecycleEventObserver
import androidx.lifecycle.compose.LocalLifecycleOwner
import com.journeyapps.barcodescanner.ScanContract
import com.journeyapps.barcodescanner.ScanOptions
import kotlinx.coroutines.launch
import kotlin.concurrent.thread

class MainActivity : ComponentActivity() {
    private lateinit var store: Store
    private var message by mutableStateOf<String?>(null)
    private var busy by mutableStateOf(false)
    private val snackbar = SnackbarHostState()

    private val scan = registerForActivityResult(ScanContract()) { result ->
        val offer = result.contents?.let(::parseOffer)
        if (result.contents != null && offer == null) message = "That is not a pairing code from the PC app."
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
    private val runtime = registerForActivityResult(ActivityResultContracts.RequestMultiplePermissions()) {
        if (store.paired) LinkService.start(this)  // pick up the new permissions
    }
    private val pickFiles = registerForActivityResult(ActivityResultContracts.OpenMultipleDocuments()) { uris ->
        if (uris.isNotEmpty()) send(uris)
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        store = Store(this)
        enableEdgeToEdge()
        window.isNavigationBarContrastEnforced = false  // our own frost already sits under the gesture bar
        if (store.paired) LinkService.start(this)
        setContent {
            val dark = isSystemInDarkTheme()
            val context = LocalContext.current
            val glass = remember(dark) { glassColors(dark) }
            CompositionLocalProvider(LocalGlass provides glass, LocalReduceMotion provides reduceMotion(context)) {
                MaterialTheme(colorScheme = if (dark) darkColorScheme(primary = glass.accent) else lightColorScheme(primary = glass.accent),
                    typography = remember { interTypography() }) {
                    Box(Modifier.fillMaxSize().background(glass.scrim)) {
                        val status by LinkState.status.collectAsState()
                        Screen(status)
                        SnackbarHost(snackbar, Modifier.align(Alignment.BottomCenter).safeDrawingPadding())
                    }
                }
            }
        }
    }

    private fun send(uris: List<Uri>) {
        if (Bridge.link == null) return show("Not connected to your PC")
        show("Sending ${uris.size} file(s) to ${store.pcName}…")
        val app = applicationContext
        thread { uris.forEach { runCatching { PhoneFiles.sendUri(app, it) } } }
    }

    private fun pasteToPc() {
        if (Bridge.link == null) return show("Not connected to your PC")
        // apps in the foreground may read the clipboard, so this works only from this screen
        val text = getSystemService(ClipboardManager::class.java).primaryClip?.getItemAt(0)?.coerceToText(this)?.toString()
        if (text.isNullOrEmpty()) return show("The clipboard has no text")
        Bridge.send(msg("clipboard", "text" to text.take(1024 * 1024)))
        show("Copied to ${store.pcName}")
    }

    private var pending by mutableStateOf<String?>(null)
    private fun show(text: String) { pending = text }

    private fun ask(step: Steps.Step) = when (step.id) {
        "notify" -> if (Build.VERSION.SDK_INT >= 33) notifications.launch(Manifest.permission.POST_NOTIFICATIONS) else Unit
        "listener" -> startActivity(Intent(Settings.ACTION_NOTIFICATION_LISTENER_SETTINGS))
        "data" -> runtime.launch(PhoneData.PERMISSIONS)
        "photos" -> runtime.launch(arrayOf(PhoneFiles.PHOTO_PERMISSION))
        "dnd" -> startActivity(Intent(Settings.ACTION_NOTIFICATION_POLICY_ACCESS_SETTINGS))
        "control" -> startActivity(Intent(Settings.ACTION_ACCESSIBILITY_SETTINGS))
        "usage" -> startActivity(Intent(Settings.ACTION_USAGE_ACCESS_SETTINGS))
        "files" -> startActivity(Intent(Settings.ACTION_MANAGE_APP_ALL_FILES_ACCESS_PERMISSION, Uri.parse("package:$packageName")))
        "battery" -> @Suppress("BatteryLife") startActivity(
            Intent(Settings.ACTION_REQUEST_IGNORE_BATTERY_OPTIMIZATIONS, Uri.parse("package:$packageName")))
        else -> Unit
    }

    private fun granted(): Map<String, Boolean> = mapOf(
        "notify" to (Build.VERSION.SDK_INT < 33 ||
            checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) == PackageManager.PERMISSION_GRANTED),
        "listener" to NotificationBridge.granted(this),
        "data" to PhoneData.granted(this),
        "photos" to PhoneFiles.photosAllowed(this),
        "dnd" to PhoneStatus.dndAllowed(this),
        "control" to RealinkAccessibility.granted(this),
        "usage" to Apps.usageAllowed(this),
        "files" to android.os.Environment.isExternalStorageManager(),
        "battery" to getSystemService(PowerManager::class.java).isIgnoringBatteryOptimizations(packageName),
    )


    private fun unpair() {
        store.forget()
        stopService(Intent(this, LinkService::class.java))
        LinkState.status.value = LinkStatus.Unpaired
    }

    @Composable
    private fun Screen(status: LinkStatus) {
        val g = LocalGlass.current
        val reduce = LocalReduceMotion.current
        val scope = rememberCoroutineScope()
        LaunchedEffect(pending) {
            pending?.let { text -> pending = null; scope.launch { snackbar.showSnackbar(text) } }
        }
        val paired = store.paired && status != LinkStatus.Unpaired
        Column(
            Modifier.fillMaxSize().safeDrawingPadding().verticalScroll(rememberScrollState())
                .padding(horizontal = 18.dp).padding(bottom = 24.dp),
        ) {
            TopRow(paired)
            AnimatedContent(paired, transitionSpec = {
                if (reduce) fadeIn() togetherWith fadeOut()
                else (fadeIn(calm()) + scaleIn(calm(), initialScale = 0.97f)) togetherWith fadeOut(calm(0.25f))
            }, label = "screen") { isPaired ->
                Column { if (isPaired) Home(status) else Welcome() }
            }
            message?.let { Text(it, color = g.error, fontSize = 15.sp, modifier = Modifier.padding(top = 16.dp)) }
        }
    }

    @Composable
    private fun TopRow(paired: Boolean) {
        val g = LocalGlass.current
        var menu by remember { mutableStateOf(false) }
        Row(Modifier.fillMaxWidth().height(64.dp), verticalAlignment = Alignment.CenterVertically) {
            Text(stringResource(R.string.app_name), color = g.ink, fontSize = 17.sp,
                fontWeight = FontWeight.SemiBold, letterSpacing = (-0.2).sp, modifier = Modifier.weight(1f))
            if (paired) Box {
                GlassPanel(Modifier.size(40.dp).pressable("Phone options") { menu = true }, CircleShape) {
                    Text(store.pcName.take(2).uppercase(), color = g.ink, fontSize = 14.sp, fontWeight = FontWeight.SemiBold,
                        modifier = Modifier.align(Alignment.Center))
                }
                DropdownMenu(menu, { menu = false }) {
                    DropdownMenuItem({ Text("Unpair from ${store.pcName}") }, { menu = false; unpair() })
                }
            }
        }
    }

    @Composable
    private fun Welcome() {
        val g = LocalGlass.current
        GlassPanel(Modifier.fillMaxWidth()) {
            Column(Modifier.padding(22.dp)) {
                Text("Link this phone\nto your PC", color = g.ink, fontSize = 32.sp, lineHeight = 36.sp,
                    fontWeight = FontWeight.Bold, letterSpacing = (-0.9).sp)
                Spacer(Modifier.height(20.dp))
                LinkDrawing(live = false)
                Spacer(Modifier.height(16.dp))
                Text("On the PC open the app, then Settings › My Devices › Pair. A code appears; scan it here.",
                    color = g.sub, fontSize = 15.sp, lineHeight = 21.sp)
                Spacer(Modifier.height(20.dp))
                InkButton(if (busy) "Linking…" else "Scan the code", enabled = !busy) {
                    message = null
                    scan.launch(ScanOptions().setDesiredBarcodeFormats(ScanOptions.QR_CODE)
                        .setPrompt("Point at the code on your PC").setBeepEnabled(false).setOrientationLocked(false))
                }
            }
        }
        Text("Works over your Wi-Fi only. No account, nothing leaves your home network.",
            color = g.sub, fontSize = 13.sp, modifier = Modifier.padding(top = 16.dp, start = 6.dp))
    }

    @OptIn(ExperimentalLayoutApi::class)
    @Composable
    private fun Home(status: LinkStatus) {
        val g = LocalGlass.current
        val haptics = LocalHapticFeedback.current
        var tick by remember { mutableIntStateOf(0) }
        val lifecycle = LocalLifecycleOwner.current.lifecycle
        DisposableEffect(lifecycle) {
            val observer = LifecycleEventObserver { _, e -> if (e == Lifecycle.Event.ON_RESUME) tick++ }
            lifecycle.addObserver(observer)
            onDispose { lifecycle.removeObserver(observer) }
        }
        val steps = remember(tick) { Steps.state(granted()) }
        var lastLeft by remember { mutableIntStateOf(steps.left) }
        LaunchedEffect(steps.left) {
            if (steps.left < lastLeft) haptics.performHapticFeedback(HapticFeedbackType.LongPress)  // a step just finished
            lastLeft = steps.left
        }

        val (stateText, stateColor, live) = when (status) {
            is LinkStatus.Connected -> Triple("Linked over Wi-Fi, encrypted", g.accent, true)
            LinkStatus.WrongPc -> Triple("Not your PC", g.error, false)
            else -> Triple("Looking for it on this Wi-Fi", g.warn, false)
        }
        GlassPanel(Modifier.fillMaxWidth()) {
            Column(Modifier.padding(22.dp)) {
                Text(store.pcName, color = g.ink, fontSize = 34.sp, lineHeight = 38.sp, fontWeight = FontWeight.Bold,
                    letterSpacing = (-1).sp, maxLines = 2)
                Spacer(Modifier.height(6.dp))
                StateLine(stateText, stateColor, breathing = live)
                Spacer(Modifier.height(22.dp))
                LinkDrawing(live)
            }
        }

        Row(Modifier.fillMaxWidth().padding(start = 6.dp, end = 6.dp, top = 26.dp, bottom = 12.dp),
            verticalAlignment = Alignment.CenterVertically) {
            Text(Steps.headline(steps.left), color = g.ink, fontSize = 17.sp, fontWeight = FontWeight.SemiBold,
                letterSpacing = (-0.2).sp, modifier = Modifier.weight(1f))
            if (steps.left > 0) Row(horizontalArrangement = Arrangement.spacedBy(5.dp)) {
                Steps.ALL.forEach { s ->
                    val done = steps.done.contains(s)
                    val alpha by animateFloatAsState(if (done) 1f else 0f, calm(), label = "bar")
                    Box(Modifier.width(18.dp).height(5.dp).clip(RoundedCornerShape(3.dp)).background(g.track)) {
                        Box(Modifier.fillMaxSize().background(g.accent.copy(alpha = alpha)))
                    }
                }
            }
        }

        AnimatedContent(steps.next, transitionSpec = {
            (fadeIn(calm()) + scaleIn(calm(), initialScale = 0.96f)) togetherWith fadeOut(calm(0.25f))
        }, label = "next") { next ->
            if (next != null) GlassPanel(Modifier.fillMaxWidth().animateContentSize(calm())) {
                Row(Modifier.padding(18.dp)) {
                    GlassPanel(Modifier.size(42.dp), RoundedCornerShape(14.dp)) {
                        Text("${Steps.ALL.indexOf(next) + 1}", color = g.ink, fontSize = 17.sp, fontWeight = FontWeight.Bold,
                            modifier = Modifier.align(Alignment.Center))
                    }
                    Column(Modifier.padding(start = 14.dp)) {
                        Text(next.title, color = g.ink, fontSize = 17.sp, fontWeight = FontWeight.SemiBold)
                        Text(next.reason, color = g.sub, fontSize = 14.sp, lineHeight = 19.sp, modifier = Modifier.padding(top = 3.dp))
                        if (next.hint.isNotEmpty()) Text(next.hint, color = g.sub, fontSize = 12.sp, lineHeight = 16.sp,
                            modifier = Modifier.padding(top = 6.dp))
                        Spacer(Modifier.height(14.dp))
                        InkButton("Allow", compact = true) { ask(next) }
                    }
                }
            } else GlassPanel(Modifier.fillMaxWidth()) {
                Row(Modifier.padding(20.dp), verticalAlignment = Alignment.CenterVertically) {
                    Glyph(GlyphKind.Check, g.accent, Modifier.size(22.dp))
                    Text("Everything is allowed. You can close this app; it keeps working.", color = g.sub, fontSize = 15.sp,
                        lineHeight = 21.sp, modifier = Modifier.padding(start = 12.dp))
                }
            }
        }

        if (steps.left > 0 && steps.done.isNotEmpty()) FlowRow(Modifier.padding(top = 12.dp, start = 2.dp),
            horizontalArrangement = Arrangement.spacedBy(8.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            steps.done.forEach { Chip(it.chip, mark = true) }
        }

        Row(Modifier.fillMaxWidth().padding(top = 16.dp), horizontalArrangement = Arrangement.spacedBy(12.dp)) {
            Action(GlyphKind.Send, "Send to PC", "Files from this phone", Modifier.weight(1f)) { pickFiles.launch(arrayOf("*/*")) }
            Action(GlyphKind.Paste, "Paste to PC", "What you copied here", Modifier.weight(1f)) { pasteToPc() }
        }
    }

    @Composable
    private fun Action(icon: GlyphKind, title: String, detail: String, modifier: Modifier, onClick: () -> Unit) {
        val g = LocalGlass.current
        GlassPanel(modifier.heightIn(min = 104.dp).pressable(title, onClick = onClick)) {
            Column(Modifier.padding(16.dp)) {
                Box(Modifier.size(36.dp).clip(RoundedCornerShape(11.dp)).background(g.accent.copy(alpha = 0.14f)),
                    contentAlignment = Alignment.Center) { Glyph(icon, g.accent, Modifier.size(20.dp)) }
                Spacer(Modifier.height(14.dp))
                Text(title, color = g.ink, fontSize = 16.sp, fontWeight = FontWeight.SemiBold, letterSpacing = (-0.2).sp)
                Text(detail, color = g.sub, fontSize = 13.sp, lineHeight = 17.sp, modifier = Modifier.padding(top = 2.dp))
            }
        }
    }

    @Composable
    private fun InkButton(text: String, enabled: Boolean = true, compact: Boolean = false, onClick: () -> Unit) {
        val g = LocalGlass.current
        Box(
            (if (compact) Modifier else Modifier.fillMaxWidth()).heightIn(min = 48.dp)
                .clip(RoundedCornerShape(24.dp)).background(if (enabled) g.ink else g.track)
                .pressable(text, enabled, onClick).padding(horizontal = 22.dp),
            contentAlignment = Alignment.Center,
        ) { Text(text, color = g.onInk, fontSize = 15.sp, fontWeight = FontWeight.SemiBold) }
    }
}
