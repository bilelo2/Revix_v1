package com.revix.app.navigation

import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.revix.core.common.AppDispatchers
import com.revix.core.security.SessionManager
import com.revix.feature.auth.AuthRepository
import dagger.hilt.android.lifecycle.HiltViewModel
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.combine
import kotlinx.coroutines.launch
import javax.inject.Inject

data class MainUiState(
    val loggedIn: Boolean = false,
    val mustChange: Boolean = false,
    val expired: Boolean = false,
    val workshopName: String = "",
    val userName: String = "",
    val role: String = "",
)

@HiltViewModel
class MainViewModel @Inject constructor(
    private val session: SessionManager,
    private val authRepository: AuthRepository,
    private val dispatchers: AppDispatchers,
) : ViewModel() {

    private val _ui = MutableStateFlow(snapshot())
    val ui = _ui.asStateFlow()

    init {
        // Qualquer mudança de sessão (save/clear/expire) recalcula o gate.
        viewModelScope.launch {
            combine(session.changes, session.authExpired) { _, expired -> expired to snapshot() }
                .collect { (expired, state) ->
                    _ui.value = if (expired) state.copy(expired = true) else state
                }
        }
    }

    fun logout() {
        viewModelScope.launch(dispatchers.io) {
            authRepository.logout()
        }
    }

    private fun snapshot(): MainUiState {
        val current = session.snapshot()
        return MainUiState(
            loggedIn = session.isLoggedIn(),
            mustChange = session.mustChange(),
            workshopName = current?.user?.tenantName.orEmpty().ifBlank { current?.user?.tenantSlug.orEmpty() },
            userName = current?.user?.name.orEmpty(),
            role = current?.user?.role.orEmpty(),
        )
    }
}
