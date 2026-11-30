package com.revix.feature.sync

import com.revix.core.common.AppError

/** Regras puras da outbox — testáveis sem Android. */
object OutboxPolicy {
    enum class Decision { RETRY, CONFLICT, TERMINAL, SIGN_OUT }

    const val MAX_ATTEMPTS = 7

    /** Teto de ciclos 401 → novo login para a mesma operação. */
    const val MAX_AUTH_RESETS = 3

    /** Backoff exponencial com teto de 1 hora. */
    fun delayMillis(attempts: Int): Long {
        val exp = (attempts - 1).coerceAtLeast(0).coerceAtMost(6)
        return (15_000L * (1L shl exp)).coerceAtMost(3_600_000L)
    }

    /**
     * 409 (mesma chave/payload diferente) e 422 (versao desatualizada) SÃO
     * conflitos: nunca reenviar automaticamente com versao nova — o usuario
     * reabre a OS e confirma. Erros de rede/5xx sao transitivos.
     */
    fun decision(error: AppError): Decision = when (error) {
        is AppError.Offline -> Decision.RETRY
        is AppError.Unknown -> Decision.RETRY
        is AppError.Http -> if (error.code >= 500 || error.code == 425) {
            Decision.RETRY
        } else {
            Decision.TERMINAL
        }
        is AppError.SessionExpired -> Decision.SIGN_OUT
        is AppError.Conflict -> Decision.CONFLICT
        is AppError.Validation -> Decision.CONFLICT
        is AppError.Forbidden, is AppError.NotFound -> Decision.TERMINAL
    }

    fun isRetryable(status: String): Boolean = status in setOf(
        com.revix.core.database.PendingOperationEntity.STATUS_PENDENTE,
        com.revix.core.database.PendingOperationEntity.STATUS_PROCESSANDO,
    )
}
