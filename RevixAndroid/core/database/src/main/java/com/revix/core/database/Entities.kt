package com.revix.core.database

import androidx.room.ColumnInfo
import androidx.room.Entity

/** Cache de OS.tenant_id e o slug da oficina — nunca misturar oficinas. */
@Entity(tableName = "orders", primaryKeys = ["tenant_id", "numero"])
data class OrderEntity(
    @ColumnInfo(name = "tenant_id") val tenantId: String,
    @ColumnInfo(name = "numero") val numero: String,
    val status: String = "",
    val data: String = "",
    @ColumnInfo(name = "cliente_nome") val clienteNome: String = "",
    @ColumnInfo(name = "veic_marca") val veicMarca: String = "",
    @ColumnInfo(name = "veic_modelo") val veicModelo: String = "",
    @ColumnInfo(name = "veic_placa") val veicPlaca: String = "",
    @ColumnInfo(name = "veic_cor") val veicCor: String = "",
    @ColumnInfo(name = "veic_km") val veicKm: String = "",
    val defeito: String = "",
    val diagnostico: String = "",
    val versao: Int = 0,
    @ColumnInfo(name = "responsavel_id") val responsavelId: Int? = null,
    val fotos: String = "",
)

/**
 * Outbox: `id` é o UUID de idempotência (estável em todos os retries).
 * `claimToken` identifica a concessão atual do lease — atualizações finais só
 * são aceitas de quem possui o token. `authResets` limita ciclos 401→login.
 */
@Entity(tableName = "pending_operations", primaryKeys = ["id"])
data class PendingOperationEntity(
    @ColumnInfo(name = "id") val id: String,
    @ColumnInfo(name = "tenant_id") val tenantId: String,
    @ColumnInfo(name = "numero") val numero: String,
    val tipo: String,
    val payload: String,
    @ColumnInfo(name = "versao_base") val versaoBase: Int,
    @ColumnInfo(name = "created_at") val createdAt: Long,
    val status: String = STATUS_PENDENTE,
    val attempts: Int = 0,
    @ColumnInfo(name = "next_attempt_at") val nextAttemptAt: Long = 0L,
    @ColumnInfo(name = "last_error") val lastError: String? = null,
    @ColumnInfo(name = "claim_token") val claimToken: String? = null,
    @ColumnInfo(name = "auth_resets") val authResets: Int = 0,
) {
    companion object {
        const val STATUS_PENDENTE = "PENDENTE"
        const val STATUS_PROCESSANDO = "EM_PROCESSAMENTO"
        const val STATUS_CONFLITO = "CONFLITO"
        const val STATUS_ERRO = "ERRO"
        const val STATUS_CONCLUIDA = "CONCLUIDA"
        const val STATUS_CANCELADA = "CANCELADA"
        const val TIPO_WORK = "WORK"
        const val TIPO_PHOTO = "PHOTO"
    }
}

/** Foto local pendente de upload; caminho sempre dentro do sandbox do app. */
@Entity(tableName = "local_photos", primaryKeys = ["id"])
data class LocalPhotoEntity(
    @ColumnInfo(name = "id") val id: String,
    @ColumnInfo(name = "tenant_id") val tenantId: String,
    @ColumnInfo(name = "numero") val numero: String,
    val path: String,
    val name: String,
    val mime: String,
    @ColumnInfo(name = "created_at") val createdAt: Long,
    val sent: Boolean = false,
    @ColumnInfo(name = "operation_id") val operationId: String? = null,
)
