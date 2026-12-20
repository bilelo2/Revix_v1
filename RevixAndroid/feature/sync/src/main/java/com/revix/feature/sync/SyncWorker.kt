package com.revix.feature.sync

import android.content.Context
import com.revix.core.network.orderDetail
import androidx.hilt.work.HiltWorker
import androidx.work.CoroutineWorker
import androidx.work.WorkerParameters
import com.google.gson.Gson
import com.revix.core.common.AppClock
import com.revix.core.common.AppDispatchers
import com.revix.core.common.AppError
import com.revix.core.common.AppException
import com.revix.core.common.message
import com.revix.core.database.LocalDataStore
import com.revix.core.database.PendingDao
import com.revix.core.database.PendingOperationEntity
import com.revix.core.database.toEntity
import com.revix.core.model.WorkRequest
import com.revix.core.network.ApiService
import com.revix.core.network.safeApiCall
import com.revix.core.security.SessionManager
import dagger.assisted.Assisted
import dagger.assisted.AssistedInject
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.cancel
import kotlinx.coroutines.delay
import kotlinx.coroutines.isActive
import kotlinx.coroutines.launch
import okhttp3.MediaType.Companion.toMediaTypeOrNull
import okhttp3.MultipartBody
import okhttp3.RequestBody.Companion.asRequestBody
import java.io.File
import java.util.UUID

/**
 * Drena a outbox. `id` é o UUID de idempotência (estável nos retries);
 * `claimToken` é um UUID novo por concessão e protege contra worker B roubar
 * uma operação que o worker A ainda está enviando (fotos NÃO são idempotentes).
 */
@HiltWorker
class SyncWorker @AssistedInject constructor(
    @Assisted context: Context,
    @Assisted params: WorkerParameters,
    private val api: ApiService,
    private val store: LocalDataStore,
    private val session: SessionManager,
    private val clock: AppClock,
    private val dispatchers: AppDispatchers,
    private val gson: Gson,
) : CoroutineWorker(context, params) {

    override suspend fun doWork(): Result {
        val current = session.snapshot() ?: return Result.success()
        val tenant = current.tenantKey() ?: return Result.success()
        if (current.user.mustChange || current.user.isPlatform) return Result.success()

        val dao = store.database.pendingDao()
        var processed = 0
        while (processed < MAX_OPERATIONS_PER_RUN) {
            val now = clock.nowMillis()
            dao.releaseExpired(now)
            val operation = dao.nextPending(tenant, now) ?: break
            val token = UUID.randomUUID().toString()
            if (dao.tryClaim(operation.id, token, now + LEASE_MS) != 1) continue
            processed++

            val heartbeatScope = CoroutineScope(dispatchers.io + SupervisorJob())
            val heartbeat = heartbeatScope.launch {
                while (isActive) {
                    delay(HEARTBEAT_MS)
                    dao.renewLease(operation.id, token, clock.nowMillis() + LEASE_MS)
                }
            }

            val action = try {
                when (operation.tipo) {
                    PendingOperationEntity.TIPO_WORK -> syncWork(operation, tenant, token)
                    PendingOperationEntity.TIPO_PHOTO -> syncPhotos(operation, tenant, token)
                    else -> throw AppException(AppError.Unknown("Tipo de operação desconhecido."))
                }
                dao.updateState(
                    operation.id,
                    token,
                    PendingOperationEntity.STATUS_CONCLUIDA,
                    operation.attempts,
                    0L,
                    null,
                )
                FailureAction.CONTINUE
            } catch (e: AppException) {
                handleFailure(dao, operation, token, e.error)
            } catch (e: Exception) {
                handleFailure(dao, operation, token, AppError.Unknown(e.message ?: "Falha na sincronização."))
            } finally {
                heartbeat.cancel()
                heartbeatScope.cancel()
            }

            when (action) {
                FailureAction.RETRY -> return Result.retry()
                FailureAction.STOP -> break
                FailureAction.CONTINUE -> Unit
            }
        }
        return Result.success()
    }

    private suspend fun syncWork(
        operation: PendingOperationEntity,
        tenant: String,
        token: String,
    ) {
        val body = gson.fromJson(operation.payload, WorkRequest::class.java)
            ?: throw AppException(AppError.Validation("Payload de trabalho inválido."))
        safeApiCall { api.updateWork(operation.numero, operation.id, body) }

        val orderDao = store.database.orderDao()
        val cached = orderDao.find(tenant, operation.numero)
        if (cached != null) {
            orderDao.upsert(
                cached.copy(
                    diagnostico = body.diagnostico,
                    status = body.status,
                    versao = operation.versaoBase + 1,
                ),
            )
        }
        refreshTechnical(operation.numero, tenant)
    }

    private suspend fun syncPhotos(
        operation: PendingOperationEntity,
        tenant: String,
        token: String,
    ) {
        val photoDao = store.database.photoDao()
        val photos = photoDao.forOperation(operation.id)
        if (photos.isEmpty()) {
            throw AppException(AppError.Validation("Fotos locais não encontradas no aparelho."))
        }
        val parts = photos.map { photo ->
            val file = File(photo.path)
            if (!file.exists()) {
                throw AppException(AppError.Validation("Uma foto local foi removida do aparelho."))
            }
            MultipartBody.Part.createFormData(
                "files",
                photo.name,
                file.asRequestBody(photo.mime.toMediaTypeOrNull()),
            )
        }
        safeApiCall { api.uploadPhotos(operation.numero, parts) }
        photoDao.markSent(operation.id, token)
        refreshTechnical(operation.numero, tenant)
    }

    /** Falha ao reler a OS não invalida a escrita já confirmada. */
    private suspend fun refreshTechnical(numero: String, tenant: String) {
        runCatching { safeApiCall { api.orderDetail(numero, session.snapshot()?.user?.role) } }
            .onSuccess { store.database.orderDao().upsert(it.toEntity(tenant)) }
    }

    private enum class FailureAction { CONTINUE, RETRY, STOP }

    private suspend fun handleFailure(
        dao: PendingDao,
        operation: PendingOperationEntity,
        token: String,
        error: AppError,
    ): FailureAction = when (OutboxPolicy.decision(error)) {
        OutboxPolicy.Decision.RETRY -> {
            val attempts = operation.attempts + 1
            if (attempts >= OutboxPolicy.MAX_ATTEMPTS) {
                dao.updateState(
                    operation.id, token, PendingOperationEntity.STATUS_ERRO, attempts, 0L,
                    "${error.message} (tentativas esgotadas)",
                )
                FailureAction.CONTINUE
            } else {
                dao.updateState(
                    operation.id, token, PendingOperationEntity.STATUS_PENDENTE, attempts,
                    clock.nowMillis() + OutboxPolicy.delayMillis(attempts), error.message,
                )
                FailureAction.RETRY
            }
        }
        OutboxPolicy.Decision.CONFLICT -> {
            dao.updateState(
                operation.id, token, PendingOperationEntity.STATUS_CONFLITO,
                operation.attempts, 0L, error.message,
            )
            FailureAction.CONTINUE
        }
        OutboxPolicy.Decision.TERMINAL -> {
            dao.updateState(
                operation.id, token, PendingOperationEntity.STATUS_ERRO,
                operation.attempts, 0L, error.message,
            )
            FailureAction.CONTINUE
        }
        OutboxPolicy.Decision.SIGN_OUT -> {
            // Preserva tentativas: um ciclo 401→login→401 não reinicia a contagem.
            val resets = operation.authResets + 1
            if (resets >= OutboxPolicy.MAX_AUTH_RESETS) {
                dao.updateState(
                    operation.id, token, PendingOperationEntity.STATUS_ERRO,
                    operation.attempts, 0L,
                    "${error.message} (expirações de sessão esgotadas)",
                )
            } else {
                dao.updateState(
                    operation.id, token, PendingOperationEntity.STATUS_PENDENTE,
                    operation.attempts, 0L, error.message,
                )
                dao.setAuthResets(operation.id, token, resets)
            }
            session.onAuthExpired()
            FailureAction.STOP
        }
    }

    private companion object {
        const val MAX_OPERATIONS_PER_RUN = 5
        // Dimensionado para o pior caso (20 fotos de 8 MB) e renovado a cada 30 s.
        const val LEASE_MS = 600_000L
        const val HEARTBEAT_MS = 30_000L
    }
}
