package io.github.realink

import android.content.Context
import android.provider.Settings
import androidx.compose.animation.core.FastOutSlowInEasing
import androidx.compose.animation.core.LinearEasing
import androidx.compose.animation.core.RepeatMode
import androidx.compose.animation.core.Spring
import androidx.compose.animation.core.animateFloat
import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.animation.core.infiniteRepeatable
import androidx.compose.animation.core.rememberInfiniteTransition
import androidx.compose.animation.core.snap
import androidx.compose.animation.core.spring
import androidx.compose.animation.core.tween
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.interaction.MutableInteractionSource
import androidx.compose.foundation.interaction.collectIsPressedAsState
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxScope
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.size
import androidx.compose.material3.LocalTextStyle
import androidx.compose.material3.Text
import androidx.compose.material3.Typography
import androidx.compose.ui.Alignment
import androidx.compose.ui.draw.shadow
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.StrokeJoin
import androidx.compose.ui.text.ExperimentalTextApi
import androidx.compose.ui.text.font.Font
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontVariation
import androidx.compose.runtime.Composable
import androidx.compose.runtime.Immutable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.remember
import androidx.compose.runtime.staticCompositionLocalOf
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.scale
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import kotlin.math.PI

/** Frosted glass over the user's own wallpaper; one accent from the wallpaper when Android offers it. */
@Immutable
data class GlassColors(
    val dark: Boolean, val scrim: Color, val ink: Color, val sub: Color, val glass: Color, val hair: Color, val edge: Color,
    val chip: Color, val track: Color, val accent: Color, val onInk: Color, val warn: Color, val error: Color,
)

/** The scrim is strong on purpose: any wallpaper, bright or busy, only tints the frost and never fights the text. */
fun glassColors(dark: Boolean): GlassColors = if (dark) GlassColors(
    dark = true, scrim = Color(0xB3000000), ink = Color(0xFFF5F5F7), sub = Color(0xA6F5F5F7), glass = Color(0xD11C1C1F),
    hair = Color(0x1AFFFFFF), edge = Color(0x3DFFFFFF), chip = Color(0x1AFFFFFF), track = Color(0x33FFFFFF),
    accent = Color(0xFFB9A7FF), onInk = Color(0xFF111114), warn = Color(0xFFFFC56B), error = Color(0xFFFF8A80),
) else GlassColors(
    dark = false, scrim = Color(0xEBF2F2F7), ink = Color(0xFF111114), sub = Color(0x9E111114), glass = Color(0xEBFFFFFF),
    hair = Color(0x14000000), edge = Color(0xFFFFFFFF), chip = Color(0x0D111114), track = Color(0x1F111114),
    accent = Color(0xFF5B4CF0), onInk = Color(0xFFFFFFFF), warn = Color(0xFF9A5B00), error = Color(0xFFB3261E),
)

/** Our own face, so a phone-wide novelty font never reaches this app. Inter, SIL OFL 1.1. */
@OptIn(ExperimentalTextApi::class)
val Inter = FontFamily(listOf(400, 500, 600, 700).map { w ->
    Font(R.font.inter, FontWeight(w), variationSettings = FontVariation.Settings(FontVariation.weight(w)))
})

fun interTypography() = Typography().run {
    fun TextStyle.inter() = copy(fontFamily = Inter)
    Typography(displayLarge.inter(), displayMedium.inter(), displaySmall.inter(), headlineLarge.inter(),
        headlineMedium.inter(), headlineSmall.inter(), titleLarge.inter(), titleMedium.inter(), titleSmall.inter(),
        bodyLarge.inter(), bodyMedium.inter(), bodySmall.inter(), labelLarge.inter(), labelMedium.inter(), labelSmall.inter())
}

val LocalGlass = staticCompositionLocalOf { GlassColors(false, Color.Black, Color.White, Color.Gray, Color.DarkGray,
    Color.Gray, Color.Gray, Color.Gray, Color.Gray, Color.Magenta, Color.Black, Color.Yellow, Color.Red) }
val LocalReduceMotion = staticCompositionLocalOf { false }

fun reduceMotion(context: Context) =
    Settings.Global.getFloat(context.contentResolver, Settings.Global.ANIMATOR_DURATION_SCALE, 1f) == 0f

/** apple-design: a critically damped spring described by its response time. */
private fun stiffness(responseSeconds: Float) = ((2 * PI / responseSeconds) * (2 * PI / responseSeconds)).toFloat()
fun <T> calm(response: Float = 0.35f) = spring<T>(dampingRatio = Spring.DampingRatioNoBouncy, stiffness = stiffness(response))

val Corner = RoundedCornerShape(28.dp)

/** A frosted panel: translucent fill, hairline border, a brighter top edge where light catches it. */
@Composable
fun GlassPanel(modifier: Modifier = Modifier, shape: RoundedCornerShape = Corner, content: @Composable BoxScope.() -> Unit) {
    val g = LocalGlass.current
    Box(
        modifier
            // light mode lifts panels off the frost with a soft, offset shadow; dark mode relies on the edge light
            .then(if (g.dark) Modifier else Modifier.shadow(14.dp, shape, ambientColor = Color(0x0F000000), spotColor = Color(0x1F000000)))
            .clip(shape)
            .background(g.glass)
            .border(1.dp, Brush.verticalGradient(listOf(g.edge, g.hair, g.hair)), shape),
        content = content,
    )
}

/** Feedback on touch-down: the surface gives a little under the finger, and springs back. */
@Composable
fun Modifier.pressable(label: String, enabled: Boolean = true, onClick: () -> Unit): Modifier {
    val source = remember { MutableInteractionSource() }
    val pressed by source.collectIsPressedAsState()
    val reduce = LocalReduceMotion.current
    val scale by animateFloatAsState(if (pressed) 0.97f else 1f, if (reduce) snap() else calm(0.25f), label = "press")
    return this
        .scale(scale)
        .clickable(source, indication = null, enabled = enabled, onClickLabel = label, role = Role.Button, onClick = onClick)
}

@Composable
fun Chip(text: String, mark: Boolean = false) {
    val g = LocalGlass.current
    Row(Modifier.clip(RoundedCornerShape(14.dp)).background(g.chip).padding(start = if (mark) 9.dp else 12.dp, end = 12.dp, top = 7.dp, bottom = 7.dp),
        verticalAlignment = Alignment.CenterVertically) {
        if (mark) Glyph(GlyphKind.Check, g.accent, Modifier.padding(end = 6.dp).size(14.dp))
        Text(text, color = if (mark) g.ink else g.sub, fontSize = 13.sp, fontWeight = FontWeight.Medium,
            style = LocalTextStyle.current.copy(fontFeatureSettings = "tnum"))
    }
}

enum class GlyphKind { Check, Send, Paste }

/** The app's few icons, drawn in one stroke weight with round ends. */
@Composable
fun Glyph(kind: GlyphKind, color: Color, modifier: Modifier = Modifier) {
    Canvas(modifier) {
        val u = size.minDimension / 24f
        val pen = Stroke(width = 1.9f * u, cap = StrokeCap.Round, join = StrokeJoin.Round)
        fun path(vararg points: Pair<Float, Float>) = Path().apply {
            points.forEachIndexed { i, (x, y) -> if (i == 0) moveTo(x * u, y * u) else lineTo(x * u, y * u) }
        }
        when (kind) {
            GlyphKind.Check -> drawPath(path(5f to 12.5f, 10f to 17.5f, 19f to 7f), color, style = pen)
            GlyphKind.Send -> {  // arrow rising out of a tray
                drawPath(path(12f to 15f, 12f to 4f), color, style = pen)
                drawPath(path(7.5f to 8.5f, 12f to 4f, 16.5f to 8.5f), color, style = pen)
                drawPath(path(4.5f to 14f, 4.5f to 19.5f, 19.5f to 19.5f, 19.5f to 14f), color, style = pen)
            }
            GlyphKind.Paste -> {  // clipboard
                drawRoundRect(color, Offset(5f * u, 5.5f * u), Size(14f * u, 15f * u), CornerRadius(3f * u), style = pen)
                drawRoundRect(color, Offset(9f * u, 3.5f * u), Size(6f * u, 4f * u), CornerRadius(1.5f * u), style = pen)
                drawPath(path(9f to 12.5f, 15f to 12.5f), color, style = pen)
                drawPath(path(9f to 16f, 13f to 16f), color, style = pen)
            }
        }
    }
}

/** Phone, wire, PC, drawn in thin lines; a light travels the wire while the link is alive. */
@Composable
fun LinkDrawing(live: Boolean, modifier: Modifier = Modifier) {
    val g = LocalGlass.current
    val reduce = LocalReduceMotion.current
    val transition = rememberInfiniteTransition(label = "wire")
    val travel by transition.animateFloat(0f, 1f,
        infiniteRepeatable(tween(2400, easing = FastOutSlowInEasing), RepeatMode.Reverse), label = "travel")
    Canvas(modifier.fillMaxWidth().height(64.dp)) {
        val line = 1.5.dp.toPx()
        val phone = Size(30.dp.toPx(), 58.dp.toPx())
        val pc = Size(86.dp.toPx(), 52.dp.toPx())
        val midY = size.height / 2 - 3.dp.toPx()
        drawRoundRect(g.ink, Offset(0f, midY - phone.height / 2), phone, CornerRadius(8.dp.toPx()), style = Stroke(line))
        val pcLeft = size.width - pc.width
        drawRoundRect(g.ink, Offset(pcLeft, midY - pc.height / 2), pc, CornerRadius(6.dp.toPx()), style = Stroke(line))
        val standY = midY + pc.height / 2
        drawLine(g.ink, Offset(pcLeft + pc.width / 2 - 14.dp.toPx(), standY + 7.dp.toPx()),
            Offset(pcLeft + pc.width / 2 + 14.dp.toPx(), standY + 7.dp.toPx()), line)
        val start = phone.width + 10.dp.toPx()
        val end = pcLeft - 10.dp.toPx()
        drawLine(if (live) g.sub else g.track, Offset(start, midY), Offset(end, midY), line)
        if (live) {
            val at = if (reduce) 0.5f else travel
            val x = start + (end - start) * at
            drawCircle(g.accent.copy(alpha = 0.25f), 11.dp.toPx(), Offset(x, midY))
            drawCircle(g.accent, 5.dp.toPx(), Offset(x, midY))
        }
    }
}

/** The state line: a dot that breathes while connected. */
@Composable
fun StateLine(text: String, color: Color, breathing: Boolean) {
    val reduce = LocalReduceMotion.current
    val transition = rememberInfiniteTransition(label = "breath")
    val halo by transition.animateFloat(0.10f, 0.32f, infiniteRepeatable(tween(1400, easing = LinearEasing), RepeatMode.Reverse), label = "halo")
    androidx.compose.foundation.layout.Row(verticalAlignment = androidx.compose.ui.Alignment.CenterVertically) {
        Canvas(Modifier.padding(end = 8.dp).size(18.dp)) {
            val c = Offset(size.width / 2, size.height / 2)
            if (breathing) drawCircle(color.copy(alpha = if (reduce) 0.2f else halo), 9.dp.toPx(), c)
            drawCircle(color, 4.dp.toPx(), c)
        }
        Text(text, color = color, fontSize = 15.sp, fontWeight = FontWeight.Medium)
    }
}
