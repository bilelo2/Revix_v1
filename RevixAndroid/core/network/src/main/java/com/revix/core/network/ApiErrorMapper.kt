package com.revix.core.network

import com.google.gson.JsonParser
import com.revix.core.common.AppError
import com.revix.core.common.AppException
import kotlinx.coroutines.CancellationException
import retrofit2.HttpException
import java.io.IOException

/** Base URL configurada pelo app (BuildConfig/flavor), nunca VITE_*. */
interface ApiConfig {
    val baseUrl: String
}

/** Extrai `detail` de respostas FastAPI (string ou lista de erros Pydantic). */
fun extractDetail(raw: String?): String {
    if (raw.isNullOrBlank()) return ""
    return try {
        val root = JsonParser.parseString(raw)
        val detail = root.asJsonObject.get("detail") ?: return ""
        when {
            detail.isJsonPrimitive -> detail.asString
            detail.isJsonArray -> detail.asJsonArray.joinToString("; ") { item ->
                when {
                    item.isJsonObject -> item.asJsonObject.get("msg")?.asString ?: item.toString()
                    item.isJsonPrimitive -> item.asString
                    else -> item.toString()
                }
            }
            else -> detail.toString()
        }
    } catch (_: Exception) {
        raw.take(200)
    }
}

fun mapHttpError(exception: HttpException): AppError {
    val code = exception.code()
    val detail = extractDetail(exception.response()?.errorBody()?.string())
    return when (code) {
        401 -> AppError.SessionExpired(detail)
        403 -> AppError.Forbidden(detail)
        404 -> AppError.NotFound(detail)
        409 -> AppError.Conflict(detail)
        422 -> AppError.Validation(detail)
        // 425 = reserva de idempotencia expirada: transitivo, nunca perde a operação.
        425 -> AppError.Http(425, detail)
        else -> AppError.Http(code, detail)
    }
}

/** Unico ponto de conversao de erro HTTP/rede para erro de dominio. */
suspend fun <T> safeApiCall(block: suspend () -> T): T = try {
    block()
} catch (e: CancellationException) {
    throw e
} catch (e: AppException) {
    throw e
} catch (e: HttpException) {
    throw AppException(mapHttpError(e))
} catch (e: IOException) {
    throw AppException(AppError.Offline(e.message ?: "Sem conexão com a API."))
} catch (e: Exception) {
    throw AppException(AppError.Unknown(e.message ?: "Falha inesperada."))
}
