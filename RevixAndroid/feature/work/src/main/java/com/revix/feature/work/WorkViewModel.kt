package com.revix.feature.work

import android.net.Uri
import androidx.lifecycle.SavedStateHandle
import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.revix.core.common.AppDispatchers
import com.revix.core.database.LocalPhotoEntity
import com.revix.core.database.OrderEntity
import com.revix.core.database.PendingOperationEntity
import dagger.hilt.android.lifecycle.HiltViewModel
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.SharingStarted
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.stateIn
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import java.io.File
import javax.inject.Inject

data class WorkUiState(
    val diagnostico: String = "",
    val status: String = "EM EXECUÇÃO",
    val loading: Boolean = false,
    val message: String? = null,
    val error: String? = null,
)

@HiltViewModel
class WorkViewModel @Inject constructor(
    savedStateHandle: SavedStateHandle,
    private val repository: WorkRepository,
    val photoLoader: PhotoLoader,
    private val dispatchers: AppDispatchers,
) : ViewModel() {

    val numero: String = savedStateHandle.get<String>("numero") ?: ""

    val order = repository.observeOrder(numero).stateIn(
        viewModelScope, SharingStarted.WhileSubscribed(5_000), null,
    )
    val photos = repository.observePhotos(numero).stateIn(
        viewModelScope, SharingStarted.WhileSubscribed(5_000), emptyList<LocalPhotoEntity>(),
    )
    val operations = repository.observeOperations(numero).stateIn(
        viewModelScope, SharingStarted.WhileSubscribed(5_000), emptyList<PendingOperationEntity>(),
    )

    private val _ui = MutableStateFlow(WorkUiState())
    val ui = _ui.asStateFlow()

    private var seeded = false
    private var captureFile: File? = null

    init {
        refresh()
    }

    fun refresh() {
        viewModelScope.launch(dispatchers.io) {
            repository.refreshTechnical(numero).onFailure { error ->
                _ui.update { it.copy(error = error.message ?: "Falha ao abrir a OS.") }
            }
        }
    }

    fun seedFrom(orderEntity: OrderEntity?) {
        if (seeded || orderEntity == null) return
        seeded = true
        _ui.update {
            it.copy(
                diagnostico = orderEntity.diagnostico,
                status = orderEntity.status.takeIf { value ->
                    value in TECHNICAL_STATUSES
                } ?: "EM EXECUÇÃO",
            )
        }
    }

    fun onDiagnostico(value: String) = _ui.update { it.copy(diagnostico = value, message = null) }

    fun onStatus(value: String) = _ui.update { it.copy(status = value) }

    fun clearMessages() = _ui.update { it.copy(message = null, error = null) }

    fun saveWork() {
        val state = _ui.value
        _ui.update { it.copy(loading = true, error = null, message = null) }
        viewModelScope.launch(dispatchers.io) {
            repository.enqueueWork(numero, state.diagnostico, state.status).fold(
                onSuccess = {
                    _ui.update {
                        it.copy(loading = false, message = "Diagnóstico salvo na fila de sincronização.")
                    }
                },
                onFailure = { error ->
                    _ui.update { it.copy(loading = false, error = error.message ?: "Falha ao salvar.") }
                },
            )
        }
    }

    fun removePhoto(identifier: String) {
        viewModelScope.launch(dispatchers.io) {
            repository.removePhoto(numero, identifier).fold(
                onSuccess = { _ui.update { it.copy(message = "Foto removida.", error = null) } },
                onFailure = { error -> _ui.update { it.copy(error = error.message ?: "Falha ao remover a foto.") } },
            )
        }
    }

    fun prepareCapture(): Uri {
        val (uri, file) = repository.createCaptureUri()
        captureFile = file
        return uri
    }

    fun onCaptureResult(success: Boolean) {
        val file = captureFile
        captureFile = null
        if (!success || file == null) return
        viewModelScope.launch(dispatchers.io) {
            repository.addCapturedPhoto(numero, file).fold(
                onSuccess = { _ui.update { it.copy(message = "Foto adicionada à fila.") } },
                onFailure = { error -> _ui.update { it.copy(error = error.message ?: "Falha na foto.") } },
            )
        }
    }

    fun onGalleryPhoto(uri: Uri) {
        viewModelScope.launch(dispatchers.io) {
            repository.addGalleryPhoto(numero, uri).fold(
                onSuccess = { _ui.update { it.copy(message = "Foto adicionada à fila.") } },
                onFailure = { error -> _ui.update { it.copy(error = error.message ?: "Falha na foto.") } },
            )
        }
    }

    fun retryConflicts() {
        _ui.update { it.copy(loading = true, error = null, message = null) }
        viewModelScope.launch(dispatchers.io) {
            repository.retryConflicts(numero).fold(
                onSuccess = {
                    _ui.update {
                        it.copy(
                            loading = false,
                            message = "OS relida. Diagnóstico reenviado; fotos em conflito foram descartadas — selecione novamente.",
                        )
                    }
                },
                onFailure = { error ->
                    _ui.update { it.copy(loading = false, error = error.message ?: "Falha ao reenviar.") }
                },
            )
        }
    }

    fun discardConflicts() {
        _ui.update { it.copy(loading = true, error = null, message = null) }
        viewModelScope.launch(dispatchers.io) {
            repository.discardConflicts(numero).fold(
                onSuccess = {
                    _ui.update { it.copy(loading = false, message = "Operações em conflito descartadas.") }
                },
                onFailure = { error ->
                    _ui.update { it.copy(loading = false, error = error.message ?: "Falha ao descartar.") }
                },
            )
        }
    }

    companion object {
        val TECHNICAL_STATUSES = listOf("EM EXECUÇÃO", "AGUARDANDO PEÇA", "PRONTO")
    }
}
