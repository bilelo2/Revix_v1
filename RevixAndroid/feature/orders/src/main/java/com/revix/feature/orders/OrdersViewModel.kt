package com.revix.feature.orders

import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.revix.core.common.AppDispatchers
import com.revix.core.common.message
import com.revix.core.database.OrderEntity
import dagger.hilt.android.lifecycle.HiltViewModel
import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.Job
import kotlinx.coroutines.ensureActive
import com.revix.core.model.OrdersSummary
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.SharingStarted
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.debounce
import kotlinx.coroutines.flow.distinctUntilChanged
import kotlinx.coroutines.flow.drop
import kotlinx.coroutines.flow.flatMapLatest
import kotlinx.coroutines.flow.map
import kotlinx.coroutines.flow.stateIn
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import kotlinx.coroutines.FlowPreview
import javax.inject.Inject

data class OrdersUiState(
    val query: String = "",
    val status: String = "",
    val loading: Boolean = false,
    val error: String? = null,
    val total: Int = 0,
    val loaded: Int = 0,
    val summary: OrdersSummary? = null,
    val summaryLoading: Boolean = false,
    val summaryError: String? = null,
)

@OptIn(ExperimentalCoroutinesApi::class, FlowPreview::class)
@HiltViewModel
class OrdersViewModel @Inject constructor(
    private val repository: OrdersRepository,
    private val dispatchers: AppDispatchers,
) : ViewModel() {

    private val _ui = MutableStateFlow(OrdersUiState())
    val ui = _ui.asStateFlow()

    private val _queryInput = MutableStateFlow("")
    private var refreshJob: Job? = null
    private var summaryJob: Job? = null

    val orders = _ui
        .map { it.query to it.status }
        .distinctUntilChanged()
        .flatMapLatest { (query, status) -> repository.observe(query, status) }
        .stateIn(viewModelScope, SharingStarted.WhileSubscribed(5_000), emptyList<OrderEntity>())

    init {
        viewModelScope.launch(dispatchers.io) {
            // drop(1): o refresh inicial já é feito abaixo; só digitar dispara debounce.
            _queryInput.drop(1).debounce(300L).distinctUntilChanged().collect { refresh() }
        }
        refresh()
    }

    fun onQuery(value: String) {
        _ui.update { it.copy(query = value) }
        _queryInput.value = value
    }

    fun onStatus(value: String) {
        _ui.update { it.copy(status = value) }
        refresh()
    }

    fun refreshAll() {
        refresh()
        refreshSummary()
    }

    fun refreshSummary() {
        summaryJob?.cancel()
        _ui.update { it.copy(summaryLoading = true, summaryError = null) }
        summaryJob = viewModelScope.launch(dispatchers.io) {
            val result = repository.summary()
            ensureActive()
            result.fold(
                onSuccess = { data -> _ui.update { it.copy(summary = data, summaryLoading = false) } },
                onFailure = { error -> _ui.update { it.copy(summaryLoading = false,
                    summaryError = error.message ?: "Resumo indisponível.") } },
            )
        }
    }

    fun clearError() = _ui.update { it.copy(error = null) }

    fun refresh() {
        // Cancela busca anterior para que filtro obsoleto nunca sobrescreva o novo.
        refreshJob?.cancel()
        _ui.update { it.copy(loading = true, error = null) }
        val (query, status) = _ui.value.let { it.query to it.status }
        refreshJob = viewModelScope.launch(dispatchers.io) {
            repository.refresh(query, status).fold(
                onSuccess = { total ->
                    _ui.update { it.copy(loading = false, total = total, loaded = minOf(50, total)) }
                },
                onFailure = { error ->
                    _ui.update { it.copy(loading = false, error = error.message ?: "Falha ao carregar OS.") }
                },
            )
        }
    }

    fun loadMore() {
        val state = _ui.value
        if (state.loading || state.loaded >= state.total) return
        _ui.update { it.copy(loading = true) }
        viewModelScope.launch(dispatchers.io) {
            repository.loadMore(state.loaded, state.query, state.status).fold(
                onSuccess = { total ->
                    _ui.update {
                        it.copy(loading = false, total = total, loaded = minOf(it.loaded + 50, total))
                    }
                },
                onFailure = { error ->
                    _ui.update { it.copy(loading = false, error = error.message ?: "Falha ao paginar.") }
                },
            )
        }
    }
}
