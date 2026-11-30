package com.revix.core.database

import android.content.Context
import androidx.room.Room
import androidx.test.core.app.ApplicationProvider
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.runBlocking
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config

/** Room em memória com duas oficinas: nada pode vazar entre tenants. */
@RunWith(RobolectricTestRunner::class)
@Config(sdk = [28])
class TenantIsolationTest {

    private lateinit var database: RevixDatabase

    @Before
    fun setUp() {
        val context = ApplicationProvider.getApplicationContext<Context>()
        database = Room.inMemoryDatabaseBuilder(context, RevixDatabase::class.java)
            .allowMainThreadQueries()
            .build()
    }

    @After
    fun tearDown() {
        database.close()
    }

    @Test
    fun two_tenants_are_isolated_and_clear_all_removes_everything() = runBlocking {
        val a = "oficina-a"
        val b = "oficina-b"
        val orders = database.orderDao()
        val pending = database.pendingDao()
        val photos = database.photoDao()

        orders.upsertAll(
            listOf(
                OrderEntity(tenantId = a, numero = "00001"),
                OrderEntity(tenantId = b, numero = "00001"),
            ),
        )
        pending.insert(
            PendingOperationEntity(
                id = "op-a", tenantId = a, numero = "00001", tipo = PendingOperationEntity.TIPO_WORK,
                payload = "{}", versaoBase = 1, createdAt = 0L,
            ),
        )
        pending.insert(
            PendingOperationEntity(
                id = "op-b", tenantId = b, numero = "00001", tipo = PendingOperationEntity.TIPO_WORK,
                payload = "{}", versaoBase = 1, createdAt = 0L,
            ),
        )
        photos.insert(
            LocalPhotoEntity(
                id = "foto-a", tenantId = a, numero = "00001", path = "/a.jpg",
                name = "a.jpg", mime = "image/jpeg", createdAt = 0L, operationId = "op-a",
            ),
        )
        photos.insert(
            LocalPhotoEntity(
                id = "foto-b", tenantId = b, numero = "00001", path = "/b.jpg",
                name = "b.jpg", mime = "image/jpeg", createdAt = 0L, operationId = "op-b",
            ),
        )

        assertEquals(1, orders.observe(a, "", "").first().size)
        assertEquals(1, orders.observe(b, "", "").first().size)
        assertEquals("op-a", pending.nextPending(a, Long.MAX_VALUE)?.id)
        assertEquals("op-b", pending.nextPending(b, Long.MAX_VALUE)?.id)
        assertEquals(1, photos.forOperation("op-a").size)
        assertEquals(1, photos.forOperation("op-b").size)

        database.clearEverything()

        assertTrue(orders.observe(a, "", "").first().isEmpty())
        assertTrue(orders.observe(b, "", "").first().isEmpty())
        assertNull(pending.nextPending(a, Long.MAX_VALUE))
        assertNull(pending.nextPending(b, Long.MAX_VALUE))
        assertTrue(photos.forOperation("op-a").isEmpty())
        assertTrue(photos.forOperation("op-b").isEmpty())
    }

    @Test
    fun claim_token_guards_double_claim_and_final_updates() = runBlocking {
        val dao = database.pendingDao()
        dao.insert(
            PendingOperationEntity(
                id = "op-concorrencia", tenantId = "oficina-a", numero = "00002",
                tipo = PendingOperationEntity.TIPO_PHOTO, payload = "foto.jpg",
                versaoBase = 0, createdAt = 0L,
            ),
        )

        assertEquals(1, dao.tryClaim("op-concorrencia", "token-A", 600_000L))
        // Worker B não consegue reivindicar nem sobrescrever o resultado de A.
        assertEquals(0, dao.tryClaim("op-concorrencia", "token-B", 600_000L))
        assertEquals(
            0,
            dao.updateState(
                "op-concorrencia", "token-B", PendingOperationEntity.STATUS_CONCLUIDA, 1, 0L, null,
            ),
        )
        val claimed = dao.nextPending("oficina-a", Long.MAX_VALUE)
        // Ainda EM_PROCESSAMENTO, logo nextPending não devolve a operação.
        assertEquals(null, claimed)

        assertEquals(1, dao.renewLease("op-concorrencia", "token-A", 1_200_000L))
        assertEquals(
            1,
            dao.updateState(
                "op-concorrencia", "token-A", PendingOperationEntity.STATUS_CONCLUIDA, 1, 0L, null,
            ),
        )
        val done = dao.forOrder("oficina-a", "00002").single()
        assertEquals(PendingOperationEntity.STATUS_CONCLUIDA, done.status)
        assertEquals("token-A", done.claimToken)
    }

    @Test
    fun uuid_and_claim_token_survive_every_retry() = runBlocking {
        val dao = database.pendingDao()
        val originalId = "op-uuid-estavel"
        val token = "token-retries"
        dao.insert(
            PendingOperationEntity(
                id = originalId, tenantId = "oficina-b", numero = "00003",
                tipo = PendingOperationEntity.TIPO_WORK, payload = "{}",
                versaoBase = 1, createdAt = 0L,
            ),
        )
        assertEquals(1, dao.tryClaim(originalId, token, 600_000L))

        repeat(7) { attempt ->
            assertEquals(
                1,
                dao.updateState(
                    originalId, token, PendingOperationEntity.STATUS_PENDENTE, attempt + 1, 0L, "erro",
                ),
            )
        }

        val after = dao.forOrder("oficina-b", "00003").single()
        assertEquals(originalId, after.id)
        assertEquals(token, after.claimToken)
        assertEquals(7, after.attempts)
    }
}
