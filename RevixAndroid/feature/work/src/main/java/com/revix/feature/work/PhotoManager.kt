package com.revix.feature.work

import android.content.Context
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.net.Uri
import androidx.core.content.FileProvider
import com.revix.core.common.AppDispatchers
import com.revix.core.database.LocalPhotoEntity
import dagger.hilt.android.qualifiers.ApplicationContext
import kotlinx.coroutines.withContext
import java.io.ByteArrayOutputStream
import java.io.File
import java.io.FileOutputStream
import java.util.UUID
import javax.inject.Inject
import javax.inject.Singleton
import kotlin.math.ceil
import kotlin.math.max

/**
 * Fotos ficam em filesDir (nunca em cacheDir, que pode ser evictado, nem em
 * pasta publica). Reduz a imagem antes do upload para respeitar os limites
 * da API (8 MB / 25 Mpx).
 */
@Singleton
class PhotoManager @Inject constructor(
    @ApplicationContext private val context: Context,
    private val dispatchers: AppDispatchers,
) {
    private fun photosRoot(): File = File(context.filesDir, "photos")

    /** Usada em login com troca de oficina, logout e troca explícita. */
    fun clearAllFiles() {
        photosRoot().deleteRecursively()
        // Cache de fotos remotas (visualizador) também é por oficina.
        File(context.cacheDir, "photos").deleteRecursively()
    }

    fun deleteFile(path: String?) {
        path?.let { File(it).delete() }
    }

    fun createCaptureUri(): Pair<Uri, File> {
        val dir = File(photosRoot(), "incoming")
        dir.mkdirs()
        val file = File(dir, "capture-${UUID.randomUUID()}.jpg")
        val uri = FileProvider.getUriForFile(context, "${context.packageName}.fileprovider", file)
        return uri to file
    }

    suspend fun adoptCaptured(file: File, numero: String, tenant: String): LocalPhotoEntity? =
        withContext(dispatchers.io) {
            val result = process(file, numero, tenant)
            file.delete()
            result
        }

    suspend fun adoptFromGallery(uri: Uri, numero: String, tenant: String): LocalPhotoEntity? =
        withContext(dispatchers.io) {
            val dir = File(photosRoot(), "incoming")
            dir.mkdirs()
            val temp = File(dir, "gallery-${UUID.randomUUID()}.img")
            val copied = runCatching {
                context.contentResolver.openInputStream(uri)?.use { input ->
                    FileOutputStream(temp).use { output -> input.copyTo(output) }
                } != null
            }.getOrDefault(false)
            if (!copied) {
                temp.delete()
                return@withContext null
            }
            val result = process(temp, numero, tenant)
            temp.delete()
            result
        }

    private fun process(source: File, numero: String, tenant: String): LocalPhotoEntity? {
        val bounds = BitmapFactory.Options().apply { inJustDecodeBounds = true }
        BitmapFactory.decodeFile(source.path, bounds)
        if (bounds.outWidth <= 0 || bounds.outHeight <= 0) return null

        val sample = max(1, ceil(max(bounds.outWidth, bounds.outHeight) / 4000f).toInt())
        val decoded = BitmapFactory.decodeFile(
            source.path,
            BitmapFactory.Options().apply { inSampleSize = sample },
        ) ?: return null
        // A recompressão descarta o EXIF: aplica a orientação antes, senão a foto fica deitada.
        val bitmap = ExifOrientation.apply(decoded, source.path)

        val dir = File(photosRoot(), "${safe(tenant)}/${safe(numero)}")
        dir.mkdirs()
        val output = File(dir, "${UUID.randomUUID()}.jpg")
        var quality = 82
        var written = false
        while (quality >= 40) {
            val bytes = ByteArrayOutputStream().use { stream ->
                bitmap.compress(Bitmap.CompressFormat.JPEG, quality, stream)
                stream.toByteArray()
            }
            if (bytes.size <= MAX_BYTES || quality == 40) {
                FileOutputStream(output).use { it.write(bytes) }
                written = true
                break
            }
            quality -= 10
        }
        bitmap.recycle()
        if (!written) return null

        return LocalPhotoEntity(
            id = UUID.randomUUID().toString(),
            tenantId = tenant,
            numero = numero,
            path = output.absolutePath,
            name = output.name,
            mime = "image/jpeg",
            createdAt = System.currentTimeMillis(),
            sent = false,
            operationId = null,
        )
    }

    private fun safe(value: String): String = value.replace(Regex("[^A-Za-z0-9._-]"), "_")

    private companion object {
        const val MAX_BYTES = 8 * 1024 * 1024
    }
}
