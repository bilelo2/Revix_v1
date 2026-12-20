package com.revix.feature.work

import android.content.Context
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.util.LruCache
import com.revix.core.common.AppDispatchers
import com.revix.core.network.ApiConfig
import com.revix.core.network.PhotoUrls
import com.revix.core.security.SessionManager
import dagger.hilt.android.qualifiers.ApplicationContext
import kotlinx.coroutines.withContext
import okhttp3.OkHttpClient
import okhttp3.Request
import java.io.File
import java.util.UUID
import javax.inject.Inject
import javax.inject.Singleton
import kotlin.math.max

/**
 * Carrega fotos da OS. Remotas: GET autenticado pelo OkHttpClient do app
 * (AuthInterceptor injeta o Bearer e o Authenticator renova o token), com cache
 * em disco em cacheDir/photos/<tenant>/ (coberto pelo FileProvider) e cache de
 * Bitmap em memória. A URL só é montada para o tenant da sessão atual.
 */
@Singleton
class PhotoLoader @Inject constructor(
    @ApplicationContext private val context: Context,
    private val client: OkHttpClient,
    private val config: ApiConfig,
    private val session: SessionManager,
    private val dispatchers: AppDispatchers,
) {
    private val memory = object : LruCache<String, Bitmap>(
        (Runtime.getRuntime().maxMemory() / 8).coerceAtMost(64L * 1024 * 1024).toInt(),
    ) {
        override fun sizeOf(key: String, value: Bitmap): Int = value.byteCount
    }

    private fun cacheRoot() = File(context.cacheDir, "photos")
    private fun localRoot() = File(context.filesDir, "photos")

    private fun sessionTenants(): List<String> {
        val user = session.snapshot()?.user ?: return emptyList()
        return listOfNotNull(user.tenantId?.takeIf { it > 0 }?.toString(), user.tenantSlug)
    }

    /** Bitmap amostrado (maior lado <= maxSide) ou null se indisponível. */
    suspend fun loadRemote(identifier: String, maxSide: Int): Bitmap? = withContext(dispatchers.io) {
        val ref = PhotoUrls.parse(identifier) ?: return@withContext null
        // Valida tenant/URL antes de qualquer acesso (inclusive cache).
        val url = PhotoUrls.build(config.baseUrl, identifier, sessionTenants()) ?: return@withContext null
        val key = "R:${ref.identifier}@$maxSide"
        memory.get(key)?.let { return@withContext it }
        val file = File(File(cacheRoot(), ref.tenant), ref.file)
        if (!file.isFile) {
            if (!download(url, file)) return@withContext null
        }
        decode(file, maxSide)?.also { memory.put(key, it) }
    }

    /** Arquivo em cache (baixando se preciso) para compartilhar. */
    suspend fun remoteFile(identifier: String): File? = withContext(dispatchers.io) {
        val ref = PhotoUrls.parse(identifier) ?: return@withContext null
        val url = PhotoUrls.build(config.baseUrl, identifier, sessionTenants()) ?: return@withContext null
        val file = File(File(cacheRoot(), ref.tenant), ref.file)
        if (file.isFile || download(url, file)) file else null
    }

    suspend fun loadLocal(path: String, maxSide: Int): Bitmap? = withContext(dispatchers.io) {
        val file = localFile(path) ?: return@withContext null
        val key = "L:${file.path}@$maxSide"
        memory.get(key)?.let { return@withContext it }
        decode(file, maxSide)?.also { memory.put(key, it) }
    }

    /** Só aceita arquivos dentro do sandbox de fotos do app. */
    fun localFile(path: String): File? {
        val file = runCatching { File(path).canonicalFile }.getOrNull() ?: return null
        val root = runCatching { localRoot().canonicalFile }.getOrNull() ?: return null
        return file.takeIf { it.isFile && it.path.startsWith(root.path + File.separator) }
    }

    fun clear() {
        memory.evictAll()
        cacheRoot().deleteRecursively()
    }

    private fun download(url: okhttp3.HttpUrl, target: File): Boolean = runCatching {
        client.newCall(Request.Builder().url(url).get().build()).execute().use { response ->
            if (!response.isSuccessful) return@use false
            val type = response.body?.contentType()
            if (type != null && type.type != "image") return@use false
            val body = response.body ?: return@use false
            target.parentFile?.mkdirs()
            val temp = File(target.parentFile, "${UUID.randomUUID()}.part")
            var total = 0L
            var ok = true
            temp.outputStream().use { out ->
                body.byteStream().use { input ->
                    val buffer = ByteArray(16 * 1024)
                    while (true) {
                        val read = input.read(buffer)
                        if (read < 0) break
                        total += read
                        if (total > MAX_DOWNLOAD) { ok = false; break }
                        out.write(buffer, 0, read)
                    }
                }
            }
            if (ok && temp.renameTo(target)) true else { temp.delete(); false }
        }
    }.getOrDefault(false)

    private fun decode(file: File, maxSide: Int): Bitmap? = runCatching {
        val bounds = BitmapFactory.Options().apply { inJustDecodeBounds = true }
        BitmapFactory.decodeFile(file.path, bounds)
        if (bounds.outWidth <= 0 || bounds.outHeight <= 0) return@runCatching null
        var sample = 1
        while (max(bounds.outWidth, bounds.outHeight) / (sample * 2) >= maxSide) sample *= 2
        BitmapFactory.decodeFile(file.path, BitmapFactory.Options().apply { inSampleSize = sample })
            ?.let { ExifOrientation.apply(it, file.path) }
    }.getOrNull()

    private companion object {
        const val MAX_DOWNLOAD = 16L * 1024 * 1024
    }
}
