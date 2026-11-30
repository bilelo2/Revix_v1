package com.revix.feature.auth

import com.revix.core.common.AppDispatchers
import com.revix.core.database.LocalDataStore
import com.revix.core.model.AuthUser
import com.revix.core.model.ChangePasswordRequest
import com.revix.core.model.LoginRequest
import com.revix.core.model.LogoutRequest
import com.revix.core.network.ApiService
import com.revix.core.network.safeApiCall
import com.revix.core.security.SessionManager
import com.revix.feature.sync.SyncScheduler
import com.revix.feature.work.PhotoManager
import kotlinx.coroutines.withContext
import javax.inject.Inject
import javax.inject.Singleton

@Singleton
class AuthRepository @Inject constructor(
    private val api: ApiService,
    private val session: SessionManager,
    private val local: LocalDataStore,
    private val photos: PhotoManager,
    private val scheduler: SyncScheduler,
    private val dispatchers: AppDispatchers,
) {
    /**
     * Login por código da oficina. Nada é apagado ANTES da chamada: uma senha
     * errada ou offline não pode destruir tokens, OS, outbox nem fotos.
     * Só após sucesso, se a oficina mudou, limpamos Room/tokens/arquivos.
     */
    suspend fun login(tenant: String, username: String, password: String): Result<AuthUser> =
        withContext(dispatchers.io) {
            runCatching {
                val pair = safeApiCall {
                    api.login(LoginRequest(tenant.trim(), username.trim(), password))
                }
                val newTenant = pair.user.tenantSlug?.takeIf { it.isNotBlank() }
                    ?: pair.user.tenantId?.toString()
                val previousTenant = session.lastTenantKey() ?: session.tenantKey()
                if (previousTenant != null && newTenant != null && previousTenant != newTenant) {
                    // Troca de oficina confirmada pelo servidor: isolamento total.
                    session.clear()
                    local.clearAll()
                    photos.clearAllFiles()
                }
                session.saveSession(pair)
                // Credenciais realmente novas: zera o contador de expirações
                // da oficina e reativa a outbox preservada.
                if (newTenant != null) {
                    local.database.pendingDao().resetAuthResets(newTenant)
                }
                scheduler.enqueueNow()
                pair.user
            }
        }

    suspend fun refreshProfile(): Result<AuthUser> = withContext(dispatchers.io) {
        runCatching {
            val user = safeApiCall { api.me() }
            session.updateUser(user)
            user
        }
    }

    suspend fun changePassword(oldPassword: String, newPassword: String): Result<Unit> =
        withContext(dispatchers.io) {
            runCatching {
                safeApiCall { api.changePassword(ChangePasswordRequest(oldPassword, newPassword)) }
                // 200 é autoritativo: não depende de /me para liberar a navegação.
                session.markPasswordChanged()
                runCatching { safeApiCall { api.me() } }
                    .onSuccess { session.updateUser(it.copy(mustChange = false)) }
                scheduler.enqueueNow()
            }
        }

    suspend fun logout() = withContext(dispatchers.io) {
        val result = runCatching {
            safeApiCall { api.logout(LogoutRequest(session.refreshToken())) }
        }
        clearLocalState()
        result
    }

    suspend fun switchWorkspace() = withContext(dispatchers.io) {
        clearLocalState()
    }

    private suspend fun clearLocalState() {
        session.clear()
        local.clearAll()
        photos.clearAllFiles()
    }
}
