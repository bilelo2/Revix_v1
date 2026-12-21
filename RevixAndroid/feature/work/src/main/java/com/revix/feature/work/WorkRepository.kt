package com.revix.feature.work

import android.net.Uri
import com.revix.core.network.orderDetail
import com.google.gson.Gson
import com.revix.core.common.AppDispatchers
import com.revix.core.database.LocalDataStore
import com.revix.core.database.LocalPhotoEntity
import com.revix.core.database.OrderEntity
import com.revix.core.database.PendingOperationEntity
import com.revix.core.database.toEntity
import com.revix.core.database.toPhotoBlob
import com.revix.core.model.WorkRequest
import com.revix.core.network.ApiService
import com.revix.core.network.safeApiCall
import com.revix.core.security.SessionManager
import com.revix.feature.sync.SyncScheduler
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.flowOf
import kotlinx.coroutines.withContext
import java.io.File
import java.util.UUID
import javax.inject.Inject
import javax.inject.Singleton

@Singleton
class WorkRepository @Inject constructor(
    private val api: ApiService,
    private val store: LocalDataStore,
    private val session: SessionManager,
    private val gson: Gson,
    private val photos: PhotoManager,
    private val scheduler: SyncScheduler,
    private val dispatchers: AppDispatchers,
) {
    fun observeOrder(numero: String): Flow<OrderEntity?> {
        val tenant = session.tenantKey() ?: return flowOf(null)
        return store.database.orderDao().observeOne(tenant, numero)
    }

    fun observePhotos(numero: String): Flow<List<LocalPhotoEntity>> {
        val tenant = session.tenantKey() ?: return flowOf(emptyList())
        return store.database.photoDao().observeForOrder(tenant, numero)
    }

    fun observeOperations(numero: String): Flow<List<PendingOperationEntity>> {
        val tenant = session.tenantKey() ?: return flowOf(emptyList())
        return store.database.pendingDao().observeForOrder(tenant, numero)
    }

    suspend fun refreshTechnical(numero: String): Result<OrderEntity> = withContext(dispatchers.io) {
        runCatching {
            val tenant = requireTenant()
            val entity = safeApiCall { api.orderDetail(numero, session.snapshot()?.user?.role) }.toEntity(tenant)
            store.database.orderDao().upsert(entity)
            entity
        }
    }

    suspend fun removePhoto(numero: String, identifier: String): Result<Unit> = withContext(dispatchers.io) {
        runCatching {
            safeApiCall { api.removePhoto(numero, identifier.substringAfterLast('/')) }
            refreshTechnical(numero).getOrThrow()
            Unit
        }
    }

    suspend fun enqueueWork(numero: String, diagnostico: String, status: String): Result<Unit> =
        withContext(dispatchers.io) {
            runCatching {
                val tenant = requireTenant()
                val cached = store.database.orderDao().find(tenant, numero)
                    ?: refreshTechnical(numero).getOrThrow()
                if (cached.versao <= 0) error("Reabra a OS para carregar a versão atual.")
                if (diagnostico.isBlank()) error("Informe o diagnóstico.")
                val payload = gson.toJson(WorkRequest(diagnostico.trim(), status, cached.versao))
                store.database.pendingDao().insert(
                    PendingOperationEntity(
                        id = UUID.randomUUID().toString(),
                        tenantId = tenant,
                        numero = numero,
                        tipo = PendingOperationEntity.TIPO_WORK,
                        payload = payload,
                        versaoBase = cached.versao,
                        createdAt = System.currentTimeMillis(),
                    ),
                )
                scheduler.enqueueNow()
            }
        }

    suspend fun addGalleryPhoto(numero: String, uri: Uri): Result<Unit> =
        withContext(dispatchers.io) {
            runCatching {
                val tenant = requireTenant()
                val photo = photos.adoptFromGallery(uri, numero, tenant)
                    ?: error("Não foi possível ler a imagem escolhida.")
                enqueuePhoto(tenant, numero, photo)
            }
        }

    fun createCaptureUri(): Pair<Uri, File> = photos.createCaptureUri()

    suspend fun addCapturedPhoto(numero: String, file: File): Result<Unit> =
        withContext(dispatchers.io) {
            runCatching {
                val tenant = requireTenant()
                val photo = photos.adoptCaptured(file, numero, tenant)
                    ?: error("Não foi possível processar a foto capturada.")
                enqueuePhoto(tenant, numero, photo)
            }
        }

    private suspend fun enqueuePhoto(tenant: String, numero: String, photo: LocalPhotoEntity) {
        val operationId = UUID.randomUUID().toString()
        store.database.photoDao().insert(photo.copy(operationId = operationId))
        store.database.pendingDao().insert(
            PendingOperationEntity(
                id = operationId,
                tenantId = tenant,
                numero = numero,
                tipo = PendingOperationEntity.TIPO_PHOTO,
                payload = listOf(photo.name).toPhotoBlob(),
                versaoBase = 0,
                createdAt = System.currentTimeMillis(),
            ),
        )
        scheduler.enqueueNow()
    }

    /**
     * Conflito de WORK: a OS é relida e uma NOVA chave de idempotencia é criada
     * com a versão atual. Conflito de PHOTO: NUNCA é reenviado — o endpoint de
     * fotos não é idempotente no backend, então exigimos nova seleção do usuário.
     */
    suspend fun retryConflicts(numero: String): Result<Unit> = withContext(dispatchers.io) {
        runCatching {
            val tenant = requireTenant()
            val pendingDao = store.database.pendingDao()
            val photoDao = store.database.photoDao()
            val conflicts = pendingDao.forOrder(tenant, numero)
                .filter { it.status == PendingOperationEntity.STATUS_CONFLITO }
            if (conflicts.isEmpty()) return@runCatching

            val fresh = safeApiCall { api.orderDetail(numero, session.snapshot()?.user?.role) }.toEntity(tenant)
            store.database.orderDao().upsert(fresh)
            val now = System.currentTimeMillis()
            conflicts.forEach { old ->
                if (old.tipo == PendingOperationEntity.TIPO_PHOTO) {
                    photoDao.forOperation(old.id).forEach { photo -> photos.deleteFile(photo.path) }
                    photoDao.deleteForOperationById(old.id)
                    pendingDao.updateStatusById(old.id, PendingOperationEntity.STATUS_CANCELADA)
                } else {
                    pendingDao.updateStatusById(old.id, PendingOperationEntity.STATUS_CANCELADA)
                    val body = gson.fromJson(old.payload, WorkRequest::class.java)
                    pendingDao.insert(
                        old.copy(
                            id = UUID.randomUUID().toString(),
                            payload = gson.toJson(body.copy(versao = fresh.versao)),
                            versaoBase = fresh.versao,
                            status = PendingOperationEntity.STATUS_PENDENTE,
                            attempts = 0,
                            nextAttemptAt = 0L,
                            lastError = null,
                            claimToken = null,
                            authResets = 0,
                            createdAt = now,
                        ),
                    )
                }
            }
            scheduler.enqueueNow()
        }
    }

    /** Descarte explícito: remove operações em conflito, fotos e arquivos locais. */
    suspend fun discardConflicts(numero: String): Result<Unit> = withContext(dispatchers.io) {
        runCatching {
            val tenant = requireTenant()
            val pendingDao = store.database.pendingDao()
            val photoDao = store.database.photoDao()
            pendingDao.forOrder(tenant, numero)
                .filter { it.status == PendingOperationEntity.STATUS_CONFLITO }
                .forEach { op ->
                    photoDao.forOperation(op.id).forEach { photo -> photos.deleteFile(photo.path) }
                    photoDao.deleteForOperationById(op.id)
                    pendingDao.deleteOperationById(op.id)
                }
        }
    }

    private fun requireTenant(): String =
        session.tenantKey() ?: error("Sessão sem oficina. Entre novamente.")
}
