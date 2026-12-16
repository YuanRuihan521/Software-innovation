package cn.keji.app

import android.content.Context
import android.graphics.BitmapFactory
import android.net.Uri
import com.google.mlkit.vision.common.InputImage
import com.google.mlkit.vision.text.TextRecognition
import com.google.mlkit.vision.text.chinese.ChineseTextRecognizerOptions
import com.tom_roush.pdfbox.android.PDFBoxResourceLoader
import com.tom_roush.pdfbox.pdmodel.PDDocument
import com.tom_roush.pdfbox.text.PDFTextStripper
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.tasks.await
import kotlinx.coroutines.withContext

// Read only the selected file. Raw bytes never enter a network request.
suspend fun readLocal(context: Context, uri: Uri, page: Int?) = withContext(Dispatchers.IO) {
    val resolver = context.contentResolver
    if (page != null) {
        PDFBoxResourceLoader.init(context)
        resolver.openInputStream(uri)!!.buffered().use { stream ->
            PDDocument.load(stream).use { doc ->
                require(!doc.isEncrypted && page in 1..doc.numberOfPages)
                PDFTextStripper().apply {
                    startPage = page
                    endPage = page
                }.getText(doc)
            }
        }
    } else {
        val options = BitmapFactory.Options().apply {
            inJustDecodeBounds = true
            inSampleSize = 1
        }
        resolver.openInputStream(uri)!!.use { BitmapFactory.decodeStream(it, null, options) }
        options.inJustDecodeBounds = false
        while (maxOf(options.outWidth, options.outHeight) / options.inSampleSize > 3072) {
            options.inSampleSize *= 2
        }
        val image = resolver.openInputStream(uri)!!.use { BitmapFactory.decodeStream(it, null, options) }!!
        val recognizer = TextRecognition.getClient(ChineseTextRecognizerOptions.Builder().build())
        try {
            recognizer.process(InputImage.fromBitmap(image, 0)).await().text
        } finally {
            recognizer.close()
            image.recycle()
        }
    }
}
