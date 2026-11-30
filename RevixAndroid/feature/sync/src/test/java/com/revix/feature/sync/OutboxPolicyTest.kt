package com.revix.feature.sync

import com.revix.core.common.AppError
import org.junit.Assert.assertEquals
import org.junit.Test

class OutboxPolicyTest {

    @Test
    fun network_and_5xx_are_retried() {
        assertEquals(OutboxPolicy.Decision.RETRY, OutboxPolicy.decision(AppError.Offline("sem rede")))
        assertEquals(OutboxPolicy.Decision.RETRY, OutboxPolicy.decision(AppError.Http(503, "indisponível")))
    }

    @Test
    fun version_conflict_is_never_auto_overwritten() {
        assertEquals(
            OutboxPolicy.Decision.CONFLICT,
            OutboxPolicy.decision(AppError.Validation("A OS mudou. Atualize a tela.")),
        )
        assertEquals(
            OutboxPolicy.Decision.CONFLICT,
            OutboxPolicy.decision(AppError.Conflict("Chave já usada com outro payload.")),
        )
    }

    @Test
    fun expired_idempotency_reservation_is_retryable() {
        assertEquals(OutboxPolicy.Decision.RETRY, OutboxPolicy.decision(AppError.Http(425, "reserva expirada")))
    }

    @Test
    fun forbidden_and_session_expiry_stop_the_queue() {
        assertEquals(OutboxPolicy.Decision.TERMINAL, OutboxPolicy.decision(AppError.Forbidden("negado")))
        assertEquals(OutboxPolicy.Decision.SIGN_OUT, OutboxPolicy.decision(AppError.SessionExpired("sessão")))
    }

    @Test
    fun backoff_grows_and_is_bounded() {
        assertEquals(15_000L, OutboxPolicy.delayMillis(1))
        assertEquals(30_000L, OutboxPolicy.delayMillis(2))
        assertEquals(60_000L, OutboxPolicy.delayMillis(3))
        // Teto do expoente: apos muitas tentativas o atraso estabiliza em 16 min.
        assertEquals(960_000L, OutboxPolicy.delayMillis(99))
    }

    @Test
    fun auth_expirations_have_a_cap() {
        assertEquals(3, OutboxPolicy.MAX_AUTH_RESETS)
    }
}
