package cn.keji.app

import android.graphics.Bitmap
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.gestures.detectDragGestures
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Rect
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.PathEffect
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.input.pointer.PointerInputChange
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.unit.dp
import kotlin.math.abs
import org.json.JSONArray

/** Coordinates are relative to the displayed bitmap, never to the device screen. */
fun dragCrop(r: Rect, corner: Int, dx: Float, dy: Float): Rect {
    if (corner == -1)
        return r.translate(
            Offset(dx.coerceIn(-r.left, 1f - r.right), dy.coerceIn(-r.top, 1f - r.bottom))
        )
    val l = corner == 0 || corner == 2
    val t = corner < 2
    return Rect(
        if (l) (r.left + dx).coerceIn(0f, (r.right - .07f).coerceAtLeast(0f)) else r.left,
        if (t) (r.top + dy).coerceIn(0f, (r.bottom - .07f).coerceAtLeast(0f)) else r.top,
        if (!l) (r.right + dx).coerceIn((r.left + .07f).coerceAtMost(1f), 1f) else r.right,
        if (!t) (r.bottom + dy).coerceIn((r.top + .07f).coerceAtMost(1f), 1f) else r.bottom,
    )
}

@Composable
fun PhotoFrame(
    bitmap: Bitmap,
    selection: Rect? = null,
    lines: JSONArray? = null,
    onCrop: ((Rect) -> Unit)? = null,
) {
    val latest by rememberUpdatedState(selection)
    BoxWithConstraints(
        Modifier.fillMaxWidth()
            .height(340.dp)
            .clip(RoundedCornerShape(10.dp))
            .background(Color(0xFFE6EBEF)),
        contentAlignment = Alignment.Center,
    ) {
        val ratio = bitmap.width.toFloat() / bitmap.height
        val width = minOf(maxWidth, maxHeight * ratio)
        Box(Modifier.size(width, width / ratio)) {
            Image(
                bitmap.asImageBitmap(),
                "本机截图",
                Modifier.fillMaxSize(),
                contentScale = ContentScale.FillBounds,
            )
            Canvas(
                Modifier.fillMaxSize().pointerInput(bitmap, onCrop != null) {
                    if (onCrop == null) return@pointerInput
                    var corner = -1
                    detectDragGestures(
                        onDragStart = { p ->
                            val r = latest!!
                            val x = p.x / size.width
                            val y = p.y / size.height
                            val left = abs(x - r.left) < abs(x - r.right)
                            val top = abs(y - r.top) < abs(y - r.bottom)
                            val nearX =
                                abs(x - (if (left) r.left else r.right)) * size.width < 32.dp.toPx()
                            val nearY =
                                abs(y - (if (top) r.top else r.bottom)) * size.height < 32.dp.toPx()
                            corner =
                                if (nearX && nearY) (if (top) 0 else 2) + (if (left) 0 else 1)
                                else -1
                        }
                    ) { change: PointerInputChange, delta: Offset ->
                        change.consume()
                        onCrop(
                            dragCrop(latest!!, corner, delta.x / size.width, delta.y / size.height)
                        )
                    }
                }
            ) {
                val w = size.width
                val h = size.height
                selection?.let { r ->
                    val a = r.left * w
                    val b = r.top * h
                    val x = r.right * w
                    val y = r.bottom * h
                    val shade = Color.Black.copy(alpha = .5f)
                    drawRect(shade, Offset.Zero, Size(w, b))
                    drawRect(shade, Offset(0f, y), Size(w, h - y))
                    drawRect(shade, Offset(0f, b), Size(a, y - b))
                    drawRect(shade, Offset(x, b), Size(w - x, y - b))
                    val gold = Color(0xFFFFCB39)
                    drawRect(
                        gold,
                        Offset(a, b),
                        Size(x - a, y - b),
                        style =
                            Stroke(
                                2.dp.toPx(),
                                pathEffect = PathEffect.dashPathEffect(floatArrayOf(12f, 6f)),
                            ),
                    )
                    listOf(Offset(a, b), Offset(x, b), Offset(a, y), Offset(x, y)).forEach {
                        drawCircle(Color.White, 7.dp.toPx(), it)
                        drawCircle(gold, 5.dp.toPx(), it)
                    }
                }
                if (lines != null)
                    for (i in 0 until lines.length()) {
                        val row = lines.getJSONArray(i)
                        val start =
                            Offset(row.getDouble(0).toFloat() * w, row.getDouble(1).toFloat() * h)
                        val box =
                            Size(row.getDouble(2).toFloat() * w, row.getDouble(3).toFloat() * h)
                        drawRect(Color(0x60FFCF24), start, box)
                        drawRect(Color(0xFFCD9000), start, box, style = Stroke(1.dp.toPx()))
                    }
            }
        }
    }
}
