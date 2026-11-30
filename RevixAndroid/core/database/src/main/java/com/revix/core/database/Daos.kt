package com.revix.core.database

import androidx.room.Dao
import androidx.room.Insert
import androidx.room.OnConflictStrategy
import androidx.room.Query
import androidx.room.Transaction
import kotlinx.coroutines.flow.Flow

@Dao
abstract class OrderDao {
    @Insert(onConflict = OnConflictStrategy.REPLACE)
    abstract suspend fun upsertAll(orders: List<OrderEntity>)

    @Insert(onConflict = OnConflictStrategy.REPLACE)
    abstract suspend fun upsert(order: OrderEntity)

    @Query(
        """
        SELECT * FROM orders WHERE tenant_id = :tenant
          AND (:query = '' OR numero LIKE '%' || :query || '%'
               OR cliente_nome LIKE '%' || :query || '%'
               OR veic_placa LIKE '%' || :query || '%'
               OR veic_marca LIKE '%' || :query || '%'
               OR veic_modelo LIKE '%' || :query || '%'
               OR defeito LIKE '%' || :query || '%'
               OR diagnostico LIKE '%' || :query || '%')
          AND (:status = '' OR status = :status)
        ORDER BY numero DESC
        """
    )
    abstract fun observe(tenant: String, query: String, status: String): Flow<List<OrderEntity>>

    @Query("SELECT * FROM orders WHERE tenant_id = :tenant AND numero = :numero")
    abstract suspend fun find(tenant: String, numero: String): OrderEntity?

    @Query("SELECT * FROM orders WHERE tenant_id = :tenant AND numero = :numero")
    abstract fun observeOne(tenant: String, numero: String): Flow<OrderEntity?>

    @Query("DELETE FROM orders WHERE tenant_id = :tenant")
    abstract suspend fun clearTenant(tenant: String)

    /** Uma única transação: cancelamento no meio nunca deixa a lista vazia. */
    @Transaction
    open suspend fun replacePage(tenant: String, items: List<OrderEntity>) {
        clearTenant(tenant)
        upsertAll(items)
    }

    @Query("DELETE FROM orders")
    abstract suspend fun clearAll()
}

@Dao
interface PendingDao {
    @Insert(onConflict = OnConflictStrategy.REPLACE)
    suspend fun insert(operation: PendingOperationEntity)

    @Query(
        """
        SELECT * FROM pending_operations
        WHERE tenant_id = :tenant
          AND status = 'PENDENTE'
          AND next_attempt_at <= :now
        ORDER BY created_at ASC LIMIT 1
        """
    )
    suspend fun nextPending(tenant: String, now: Long): PendingOperationEntity?

    /**
     * Reserva atômica com token de posse. Um segundo worker com outro token
     * não consegue alterar a mesma operação enquanto o primeiro a processa.
     */
    @Query(
        """
        UPDATE pending_operations
        SET status = 'EM_PROCESSAMENTO', claim_token = :token, next_attempt_at = :leaseUntil
        WHERE id = :id AND status = 'PENDENTE'
        """
    )
    suspend fun tryClaim(id: String, token: String, leaseUntil: Long): Int

    /** Heartbeat: renova o lease enquanto o processamento continua. */
    @Query(
        """
        UPDATE pending_operations SET next_attempt_at = :leaseUntil
        WHERE id = :id AND claim_token = :token AND status = 'EM_PROCESSAMENTO'
        """
    )
    suspend fun renewLease(id: String, token: String, leaseUntil: Long): Int

    /** Recupera reservas abandonadas por processo morto e libera o token. */
    @Query(
        """
        UPDATE pending_operations
        SET status = 'PENDENTE', next_attempt_at = 0, claim_token = NULL
        WHERE status = 'EM_PROCESSAMENTO' AND next_attempt_at <= :now
        """
    )
    suspend fun releaseExpired(now: Long): Int

    @Query("SELECT * FROM pending_operations WHERE tenant_id = :tenant AND numero = :numero ORDER BY created_at DESC")
    suspend fun forOrder(tenant: String, numero: String): List<PendingOperationEntity>

    @Query("SELECT * FROM pending_operations WHERE tenant_id = :tenant AND numero = :numero ORDER BY created_at DESC")
    fun observeForOrder(tenant: String, numero: String): Flow<List<PendingOperationEntity>>

    @Query("SELECT COUNT(*) FROM pending_operations WHERE tenant_id = :tenant AND status IN ('PENDENTE','EM_PROCESSAMENTO')")
    fun countPending(tenant: String): Flow<Int>

    /** Atualização final com guarda de posse: só o dono do token altera o estado. */
    @Query(
        """
        UPDATE pending_operations
        SET status = :status, attempts = :attempts, next_attempt_at = :next, last_error = :error
        WHERE id = :id AND claim_token = :token
        """
    )
    suspend fun updateState(
        id: String,
        token: String,
        status: String,
        attempts: Int,
        next: Long,
        error: String?,
    ): Int

    @Query("UPDATE pending_operations SET status = :status WHERE id = :id AND claim_token = :token")
    suspend fun updateStatus(id: String, token: String, status: String): Int

    /** para ações explícitas da UI (conflito descartado pelo usuário). */
    @Query("UPDATE pending_operations SET status = :status WHERE id = :id")
    suspend fun updateStatusById(id: String, status: String)

    @Query("UPDATE pending_operations SET auth_resets = :value WHERE id = :id AND claim_token = :token")
    suspend fun setAuthResets(id: String, token: String, value: Int): Int

    @Query(
        """
        UPDATE pending_operations SET auth_resets = 0
        WHERE tenant_id = :tenant AND status IN ('PENDENTE', 'CONFLITO')
        """
    )
    suspend fun resetAuthResets(tenant: String): Int

    /** para descarte explícito na UI (a operação já não está em processamento). */
    @Query("DELETE FROM pending_operations WHERE id = :id")
    suspend fun deleteOperationById(id: String)

    @Query("DELETE FROM pending_operations")
    suspend fun clearAll()
}

@Dao
interface LocalPhotoDao {
    @Insert(onConflict = OnConflictStrategy.REPLACE)
    suspend fun insert(photo: LocalPhotoEntity)

    @Query("SELECT * FROM local_photos WHERE operation_id = :operationId ORDER BY created_at ASC")
    suspend fun forOperation(operationId: String): List<LocalPhotoEntity>

    @Query("SELECT * FROM local_photos WHERE tenant_id = :tenant AND numero = :numero ORDER BY created_at ASC")
    fun observeForOrder(tenant: String, numero: String): Flow<List<LocalPhotoEntity>>

    /** Guarda de posse via operação dona do claim_token. */
    @Query(
        """
        UPDATE local_photos SET sent = 1
        WHERE operation_id = :operationId
          AND EXISTS (SELECT 1 FROM pending_operations
                      WHERE id = :operationId AND claim_token = :token)
        """
    )
    suspend fun markSent(operationId: String, token: String): Int

    @Query(
        """
        DELETE FROM local_photos
        WHERE operation_id = :operationId
          AND EXISTS (SELECT 1 FROM pending_operations
                      WHERE id = :operationId AND claim_token = :token)
        """
    )
    suspend fun deleteForOperation(operationId: String, token: String): Int

    /** para descarte explícito na UI. */
    @Query("DELETE FROM local_photos WHERE operation_id = :operationId")
    suspend fun deleteForOperationById(operationId: String)

    @Query("SELECT * FROM local_photos WHERE tenant_id = :tenant AND sent = 0")
    suspend fun unsent(tenant: String): List<LocalPhotoEntity>

    @Query("DELETE FROM local_photos")
    suspend fun clearAll()
}
