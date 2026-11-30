package com.revix.core.network

import com.revix.core.common.AppDispatchers
import com.revix.core.model.RefreshRequest
import com.revix.core.security.TokenProvider
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import okhttp3.HttpUrl
import okhttp3.Interceptor
import okhttp3.Request
import okhttp3.Response
import java.util.UUID

/** HttpUrl.encodedPath SEMPRE começa com '/' — normalize antes de comparar. */
private fun HttpUrl.apiPath(): String = encodedPath.removePrefix("/")

private val PUBLIC_AUTH_PATHS = listOf(
    "api/auth/login",
    "api/auth/refresh",
    "api/auth/recovery/confirm",
    "api/platform/login",
)

class AuthInterceptor(private val tokens: TokenProvider) : Interceptor {
    override fun intercept(chain: Interceptor.Chain): Response {
        val original = chain.request()
        val path = original.url.apiPath()
        val token = tokens.accessToken()
        val request = if (token == null || PUBLIC_AUTH_PATHS.any { path.startsWith(it) }) {
            original
        } else {
            original.newBuilder().header("Authorization", "Bearer $token").build()
        }
        return chain.proceed(request)
    }
}

/**
 * Chave estavel de idempotencia. Chamadas normais (fora da outbox) recebem uma
 * chave nova por request; a outbox sempre envia a sua propria (UUID persistido).
 */
class IdempotencyKeyInterceptor : Interceptor {
    override fun intercept(chain: Interceptor.Chain): Response {
        val original = chain.request()
        val path = original.url.apiPath()
        val mutating = original.method in setOf("POST", "PUT", "PATCH")
        val request = if (
            mutating && path.startsWith("api/orders") && original.header("Idempotency-Key") == null
        ) {
            original.newBuilder()
                .header("Idempotency-Key", UUID.randomUUID().toString())
                .build()
        } else {
            original
        }
        return chain.proceed(request)
    }
}

/**
 * Refresh single-flight: 401 simultaneos renovam uma unica vez. Se outro
 * request já renovou o token, apenas troca o header e tenta de novo.
 */
class TokenAuthenticator(
    private val tokens: TokenProvider,
    private val unauthenticatedApi: ApiService,
    private val dispatchers: AppDispatchers,
) : okhttp3.Authenticator {

    private val mutex = Mutex()

    override fun authenticate(route: okhttp3.Route?, response: Response): Request? {
        val request = response.request
        val authorization = request.header("Authorization") ?: return null
        // Nunca tenta refresh em /api/auth/* (inclui /refresh): evita loop.
        if (request.url.apiPath().startsWith("api/auth/")) return null

        return runCatching {
            kotlinx.coroutines.runBlocking(dispatchers.io) {
                mutex.withLock {
                    val current = tokens.accessToken()
                    if (!current.isNullOrBlank() && "Bearer $current" != authorization) {
                        request.newBuilder().header("Authorization", "Bearer $current").build()
                    } else {
                        val refresh = tokens.refreshToken()
                        if (refresh.isNullOrBlank()) {
                            tokens.onAuthExpired()
                            null
                        } else {
                            try {
                                val pair = unauthenticatedApi.refresh(RefreshRequest(refresh))
                                tokens.saveTokens(pair.token, pair.refreshToken, pair.expiresIn)
                                request.newBuilder()
                                    .header("Authorization", "Bearer ${pair.token}")
                                    .build()
                            } catch (e: CancellationException) {
                                throw e
                            } catch (_: Exception) {
                                // Reuso de refresh revoga a familia: exige novo login.
                                tokens.onAuthExpired()
                                null
                            }
                        }
                    }
                }
            }
        }.getOrNull()
    }
}
