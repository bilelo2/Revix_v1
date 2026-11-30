package com.revix.feature.auth

import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.revix.core.common.AppDispatchers
import com.revix.core.common.message
import com.revix.core.model.AuthUser
import com.revix.core.security.SessionManager
import dagger.hilt.android.lifecycle.HiltViewModel
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import javax.inject.Inject

data class AuthUiState(
    val tenant: String = "",
    val username: String = "",
    val password: String = "",
    val oldPassword: String = "",
    val newPassword: String = "",
    val loading: Boolean = false,
    val error: String? = null,
    val mustChange: Boolean = false,
    val signedInUser: AuthUser? = null,
)

@HiltViewModel
class AuthViewModel @Inject constructor(
    private val repository: AuthRepository,
    private val session: SessionManager,
    private val dispatchers: AppDispatchers,
) : ViewModel() {

    private val _ui = MutableStateFlow(AuthUiState())
    val ui = _ui.asStateFlow()

    init {
        if (session.isLoggedIn()) {
            viewModelScope.launch(dispatchers.io) { refreshProfile() }
        }
    }

    fun onTenant(value: String) = _ui.update { it.copy(tenant = value, error = null) }

    fun onUsername(value: String) = _ui.update { it.copy(username = value, error = null) }

    fun onPassword(value: String) = _ui.update { it.copy(password = value, error = null) }

    fun onOldPassword(value: String) = _ui.update { it.copy(oldPassword = value, error = null) }

    fun onNewPassword(value: String) = _ui.update { it.copy(newPassword = value, error = null) }

    fun clearError() = _ui.update { it.copy(error = null) }

    fun submitLogin() {
        val state = _ui.value
        if (state.tenant.isBlank() || state.username.isBlank() || state.password.isBlank()) {
            _ui.update { it.copy(error = "Informe oficina, usuário e senha.") }
            return
        }
        _ui.update { it.copy(loading = true, error = null) }
        viewModelScope.launch(dispatchers.io) {
            val result = repository.login(state.tenant, state.username, state.password)
            result.fold(
                onSuccess = { user ->
                    _ui.update {
                        it.copy(
                            loading = false,
                            password = "",
                            mustChange = user.mustChange,
                            signedInUser = if (user.mustChange) null else user,
                        )
                    }
                },
                onFailure = { error ->
                    _ui.update { it.copy(loading = false, error = error.message ?: "Falha no login.") }
                },
            )
        }
    }

    fun submitPasswordChange() {
        val state = _ui.value
        if (state.oldPassword.isBlank() || state.newPassword.length < 8) {
            _ui.update { it.copy(error = "A nova senha deve ter ao menos 8 caracteres.") }
            return
        }
        _ui.update { it.copy(loading = true, error = null) }
        viewModelScope.launch(dispatchers.io) {
            repository.changePassword(state.oldPassword, state.newPassword).fold(
                onSuccess = {
                    refreshProfile()
                    _ui.update {
                        it.copy(
                            loading = false,
                            mustChange = false,
                            oldPassword = "",
                            newPassword = "",
                            signedInUser = session.snapshot()?.user,
                        )
                    }
                },
                onFailure = { error ->
                    _ui.update { it.copy(loading = false, error = error.message ?: "Falha ao trocar senha.") }
                },
            )
        }
    }

    fun consumeSignedIn() = _ui.update { it.copy(signedInUser = null) }

    private suspend fun refreshProfile() {
        repository.refreshProfile().onSuccess { user ->
            if (user.mustChange) _ui.update { it.copy(mustChange = true) }
        }
    }
}
