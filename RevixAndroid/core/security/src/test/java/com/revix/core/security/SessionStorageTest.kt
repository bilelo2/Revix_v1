package com.revix.core.security

import com.revix.core.model.AuthUser
import com.revix.core.model.TokenPairResponse
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

/** Garante que a camada de sessão não tem campo/chave de senha. */
class SessionStorageTest {

    @Test
    fun session_manager_has_no_password_field_or_preference_key() {
        val companion = SessionManager::class.java.declaredClasses
            .first { it.simpleName == "Companion" }
        val names = SessionManager::class.java.declaredFields.map { it.name } +
            companion.declaredFields.map { it.name }

        assertFalse(names.any { it.contains("password", ignoreCase = true) })
        assertFalse(names.any { it.contains("senha", ignoreCase = true) })
    }

    @Test
    fun persisted_user_and_token_pair_have_no_password_field() {
        assertTrue(AuthUser::class.java.declaredFields.none {
            it.name.contains("password", ignoreCase = true)
        })
        assertTrue(TokenPairResponse::class.java.declaredFields.none {
            it.name.contains("password", ignoreCase = true)
        })
    }
}
