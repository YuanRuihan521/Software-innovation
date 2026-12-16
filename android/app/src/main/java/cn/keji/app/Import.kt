package cn.keji.app

import android.content.Context
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.net.Uri
import androidx.compose.ui.geometry.Rect
import com.google.mlkit.vision.common.InputImage
import com.google.mlkit.vision.text.TextRecognition
import com.google.mlkit.vision.text.chinese.ChineseTextRecognizerOptions
import com.tom_roush.pdfbox.android.PDFBoxResourceLoader
import com.tom_roush.pdfbox.pdmodel.PDDocument
import com.tom_roush.pdfbox.text.PDFTextStripper
import java.io.File
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.tasks.await
import kotlinx.coroutines.withContext
import org.json.JSONArray
import org.json.JSONObject

// Read only the selected file. Raw bytes never enter a network request.
suspend fun readPage(context: Context, uri: Uri, page: Int) =
    withContext(Dispatchers.IO) {
        val resolver = context.contentResolver
        run {
            PDFBoxResourceLoader.init(context)
            resolver.openInputStream(uri)!!.buffered().use { stream ->
                PDDocument.load(stream).use { doc ->
                    require(!doc.isEncrypted && page in 1..doc.numberOfPages)
                    PDFTextStripper()
                        .apply {
                            startPage = page
                            endPage = page
                        }
                        .getText(doc)
                }
            }
        }
    }

suspend fun decodePhoto(context: Context, uri: Uri) =
    withContext(Dispatchers.IO) {
        val resolver = context.contentResolver
        val options =
            BitmapFactory.Options().apply {
                inJustDecodeBounds = true
                inSampleSize = 1
            }
        resolver.openInputStream(uri)!!.use { BitmapFactory.decodeStream(it, null, options) }
        options.inJustDecodeBounds = false
        while (maxOf(options.outWidth, options.outHeight) / options.inSampleSize > 3072) {
            options.inSampleSize *= 2
        }
        resolver.openInputStream(uri)!!.use { BitmapFactory.decodeStream(it, null, options) }!!
    }

data class LocalProof(
    val text: String,
    val bitmap: Bitmap? = null,
    val rows: JSONArray = JSONArray(),
) {
    fun save(dir: File) {
        dir.mkdirs()
        File(dir, "source.json")
            .writeText(JSONObject().put("text", text).put("rows", rows).toString())
        bitmap?.let { image ->
            File(dir, "crop.png").outputStream().use {
                image.compress(Bitmap.CompressFormat.PNG, 100, it)
            }
        }
    }

    fun matches(proof: JSONObject): JSONArray {
        val range = quoteRange(text, proof) ?: return JSONArray()
        val hits = JSONArray()
        for (row in rows.objects()) {
            val start = row.optInt("start", -1)
            val end = start + row.str("text").length
            if (start >= 0 && start <= range.last && end > range.first)
                hits.put(row.getJSONArray("box"))
        }
        return hits
    }

    companion object {
        fun load(dir: File): LocalProof? =
            runCatching {
                    val data = JSONObject(File(dir, "source.json").readText())
                    val file = File(dir, "crop.png")
                    LocalProof(
                        data.str("text"),
                        if (file.isFile) BitmapFactory.decodeFile(file.path) else null,
                        data.getJSONArray("rows"),
                    )
                }
                .getOrNull()
    }
}

suspend fun readCrop(bitmap: Bitmap, rect: Rect) =
    withContext(Dispatchers.Default) {
        val x = (rect.left * bitmap.width).toInt()
        val y = (rect.top * bitmap.height).toInt()
        val image =
            Bitmap.createBitmap(
                bitmap,
                x,
                y,
                (rect.width * bitmap.width).toInt().coerceIn(1, bitmap.width - x),
                (rect.height * bitmap.height).toInt().coerceIn(1, bitmap.height - y),
            )
        val recognizer = TextRecognition.getClient(ChineseTextRecognizerOptions.Builder().build())
        try {
            val result = recognizer.process(InputImage.fromBitmap(image, 0)).await()
            val lines = result.textBlocks.flatMap { it.lines }.filter { it.text.isNotBlank() }
            val rows = JSONArray()
            var offset = 0
            for (line in lines) {
                val start = offset
                offset += line.text.trim().length + 1
                val box = line.boundingBox ?: continue
                val coords =
                    listOf(
                        box.left.toDouble() / image.width,
                        box.top.toDouble() / image.height,
                        box.width().toDouble() / image.width,
                        box.height().toDouble() / image.height,
                    )
                rows.put(
                    JSONObject()
                        .put("start", start)
                        .put("text", line.text.trim())
                        .put("box", JSONArray(coords))
                )
            }
            LocalProof(lines.joinToString("\n") { it.text.trim() }.trim(), image, rows)
        } finally {
            recognizer.close()
        }
    }
