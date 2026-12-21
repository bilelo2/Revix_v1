package com.revix.core.network

import com.revix.core.common.AppDispatchers
import com.revix.core.model.AuthUser
import com.revix.core.model.ChangePasswordRequest
import com.revix.core.model.LoginRequest
import com.revix.core.model.LogoutRequest
import com.revix.core.model.OkResponse
import com.revix.core.model.OrdersPage
import com.revix.core.model.PhotoUploadResponse
import com.revix.core.model.RefreshRequest
import com.revix.core.model.TechnicalOrder
import com.revix.core.model.TokenPairResponse
import com.revix.core.model.WorkRequest
import com.revix.core.security.TokenProvider
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.async
import kotlinx.coroutines.awaitAll
import kotlinx.coroutines.runBlocking
import okhttp3.MultipartBody
import okhttp3.OkHttpClient
import okhttp3.Protocol
import okhttp3.Request
import okhttp3.Response
import okhttp3.mockwebserver.Dispatcher
import okhttp3.mockwebserver.MockResponse
import okhttp3.mockwebserver.MockWebServer
import okhttp3.mockwebserver.RecordedRequest
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test
import java.util.UUID
import java.util.concurrent.atomic.AtomicInteger

/** Contrato dos interceptors contra um servidor HTTP real (ALTO 2). */
class InterceptorContractTest {

    private lateinit var server: MockWebServer

    @Before
    fun setUp() {
        server = MockWebServer().also { it.start() }
    }

    @After
    fun tearDown() {
        server.shutdown()
    }

    @Test
    fun auth_token_is_omitted_on_public_paths_and_sent_on_orders() {
        val client = OkHttpClient.Builder()
            .addInterceptor(AuthInterceptor(FakeTokens("token-1")))
            .build()

        server.enqueue(MockResponse().setResponseCode(200).setBody("{}"))
        client.newCall(Request.Builder().url(server.url("/api/auth/login")).build())
            .execute().use { assertEquals(200, it.code) }
        assertNull(server.takeRequest().getHeader("Authorization"))

        server.enqueue(MockResponse().setResponseCode(200).setBody("{}"))
        client.newCall(Request.Builder().url(server.url("/api/orders")).build())
            .execute().use { assertEquals(200, it.code) }
        assertEquals("Bearer token-1", server.takeRequest().getHeader("Authorization"))
    }

    @Test
    fun idempotency_key_is_generated_only_for_order_writes_and_preserved() {
        val client = OkHttpClient.Builder()
            .addInterceptor(IdempotencyKeyInterceptor())
            .build()

        server.enqueue(MockResponse().setResponseCode(200))
        client.newCall(Request.Builder().url(server.url("/api/orders")).build())
            .execute().use {}
        assertNull(server.takeRequest().getHeader("Idempotency-Key"))

        server.enqueue(MockResponse().setResponseCode(200))
        client.newCall(
            Request.Builder().url(server.url("/api/orders")).post(okhttp3.RequestBody.create(null, "{}")).build(),
        ).execute().use {}
        val generated = server.takeRequest().getHeader("Idempotency-Key")
        assertNotNull(generated)
        assertEquals(generated, UUID.fromString(generated).toString())

        server.enqueue(MockResponse().setResponseCode(200))
        client.newCall(
            Request.Builder().url(server.url("/api/orders/1/work"))
                .header("Idempotency-Key", "chave-da-outbox")
                .put(okhttp3.RequestBody.create(null, "{}")).build(),
        ).execute().use {}
        assertEquals("chave-da-outbox", server.takeRequest().getHeader("Idempotency-Key"))
    }

    @Test
    fun authenticator_never_refreshes_on_auth_endpoints() {
        val api = FakeApiService()
        val authenticator = TokenAuthenticator(FakeTokens("old", "refresh"), api, AppDispatchers())
        val request = Request.Builder()
            .url(server.url("/api/auth/me"))
            .header("Authorization", "Bearer old")
            .build()
        val response = Response.Builder()
            .request(request)
            .protocol(Protocol.HTTP_1_1)
            .code(401)
            .message("Unauthorized")
            .build()

        assertNull(authenticator.authenticate(null, response))
        assertEquals(0, api.refreshCalls)
        assertEquals(0, server.requestCount)
    }

    @Test
    fun concurrent_401_refreshes_only_once_and_retries_with_new_token() = runBlocking {
        val tokens = FakeTokens("old", "refresh-1")
        val api = FakeApiService()
        val client = OkHttpClient.Builder()
            .addInterceptor(AuthInterceptor(tokens))
            .authenticator(TokenAuthenticator(tokens, api, AppDispatchers()))
            .build()

        val responses = AtomicInteger()
        server.dispatcher = object : Dispatcher() {
            override fun dispatch(request: RecordedRequest): MockResponse = if (responses.getAndIncrement() < 2) {
                MockResponse().setResponseCode(401)
            } else {
                MockResponse().setResponseCode(200).setBody("""{"items":[],"total":0,"limit":50,"offset":0}""")
            }
        }

        val request = Request.Builder().url(server.url("/api/orders")).build()
        val results = listOf(
            async(Dispatchers.IO) { client.newCall(request).execute().use { it.code } },
            async(Dispatchers.IO) { client.newCall(request).execute().use { it.code } },
        ).awaitAll()

        assertEquals(listOf(200, 200), results)
        assertEquals(1, api.refreshCalls)
        assertTrue(server.requestCount >= 4)
    }

    private class FakeTokens(
        private var token: String? = null,
        private var refresh: String? = null,
    ) : TokenProvider {
        override fun accessToken(): String? = token
        override fun refreshToken(): String? = refresh
        override fun saveTokens(token: String, refreshToken: String, expiresIn: Long) {
            this.token = token
            this.refresh = refreshToken
        }
        override fun clearTokens() {
            token = null
            refresh = null
        }
        override fun onAuthExpired() = clearTokens()
    }

    private class FakeApiService : ApiService {
        var refreshCalls = 0
            private set

        override suspend fun refresh(body: RefreshRequest): TokenPairResponse {
            refreshCalls++
            return TokenPairResponse("new", "refresh-2", 3600L, AuthUser())
        }

        override suspend fun login(body: LoginRequest): TokenPairResponse = unsupported()
        override suspend fun me(): AuthUser = unsupported()
        override suspend fun logout(body: LogoutRequest): OkResponse = unsupported()
        override suspend fun changePassword(body: ChangePasswordRequest): OkResponse = unsupported()
        override suspend fun orders(limit: Int, offset: Int, query: String?, status: String?): OrdersPage = unsupported()
        override suspend fun order(numero: String): com.revix.core.model.OrderItem = unsupported()
        override suspend fun technical(numero: String): TechnicalOrder = unsupported()
        override suspend fun updateWork(numero: String, idempotencyKey: String, body: WorkRequest): OkResponse = unsupported()
        override suspend fun removePhoto(numero: String, arquivo: String): com.revix.core.model.PhotoUploadResponse =
            throw UnsupportedOperationException()

        override suspend fun uploadPhotos(numero: String, files: List<MultipartBody.Part>): PhotoUploadResponse = unsupported()
        private fun unsupported(): Nothing = throw UnsupportedOperationException()
    }
}
