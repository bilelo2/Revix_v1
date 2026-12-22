package com.revix.feature.office

import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.clickable
import androidx.compose.foundation.background
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Notifications
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.hilt.navigation.compose.hiltViewModel
import androidx.lifecycle.ViewModel
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.lifecycle.viewModelScope
import com.revix.core.common.AppDispatchers
import com.revix.core.network.safeApiCall
import dagger.hilt.android.lifecycle.HiltViewModel
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import java.time.Duration
import java.time.Instant
import java.time.ZoneId
import java.time.format.DateTimeFormatter
import javax.inject.Inject

data class AvisosUi(
    val itens: List<Aviso> = emptyList(),
    val naoLidas: Int = 0,
    val carregando: Boolean = false,
    val erro: String? = null,
)

@HiltViewModel
class AvisosViewModel @Inject constructor(
    private val office: OfficeApi,
    private val dispatchers: AppDispatchers,
) : ViewModel() {
    private val _ui = MutableStateFlow(AvisosUi())
    val ui = _ui.asStateFlow()

    init {
        // Consulta a cada minuto enquanto a tela viva existir.
        viewModelScope.launch {
            while (true) {
                carregar()
                delay(60_000)
            }
        }
    }

    fun carregar() {
        viewModelScope.launch(dispatchers.io) {
            runCatching { safeApiCall { office.avisos() } }
                .onSuccess { r -> _ui.update { it.copy(itens = r.itens, naoLidas = r.naoLidas, erro = null) } }
                .onFailure { e -> _ui.update { it.copy(erro = e.message ?: "Falha ao carregar avisos.") } }
        }
    }

    fun marcar(id: Int) {
        viewModelScope.launch(dispatchers.io) {
            runCatching { safeApiCall { office.avisoLido(id).close() } }
            carregar()
        }
    }

    fun marcarTodos() {
        viewModelScope.launch(dispatchers.io) {
            runCatching { safeApiCall { office.avisosLidos().close() } }
            carregar()
        }
    }
}

/** Sino com contador para o topo da tela inicial. */
@Composable
fun SinoAvisos(onClick: () -> Unit, viewModel: AvisosViewModel = hiltViewModel()) {
    val ui by viewModel.ui.collectAsStateWithLifecycle()
    IconButton(onClick = onClick) {
        Box {
            Icon(Icons.Default.Notifications, if (ui.naoLidas > 0) "Avisos, ${ui.naoLidas} não lidos" else "Avisos",
                tint = MaterialTheme.colorScheme.inverseOnSurface)
            if (ui.naoLidas > 0) {
                Box(
                    Modifier.align(Alignment.TopEnd).offset(x = 6.dp, y = (-4).dp).defaultMinSize(minWidth = 16.dp, minHeight = 16.dp)
                        .background(MaterialTheme.colorScheme.error, CircleShape).padding(horizontal = 3.dp),
                    contentAlignment = Alignment.Center,
                ) {
                    Text(if (ui.naoLidas > 99) "99+" else ui.naoLidas.toString(), color = MaterialTheme.colorScheme.onError, fontSize = 10.sp, fontWeight = FontWeight.Bold)
                }
            }
        }
    }
}

private fun quando(iso: String?): String {
    val t = runCatching { Instant.parse(iso) }.getOrNull() ?: return ""
    val min = Duration.between(t, Instant.now()).toMinutes().coerceAtLeast(0)
    return when {
        min < 1 -> "agora"
        min < 60 -> "há $min min"
        min < 1440 -> "há ${min / 60} h"
        else -> DateTimeFormatter.ofPattern("dd/MM/yyyy").withZone(ZoneId.systemDefault()).format(t)
    }
}

@Composable
fun AvisosScreen(onBack: () -> Unit, onAbrir: (Aviso) -> Unit, viewModel: AvisosViewModel = hiltViewModel()) {
    val ui by viewModel.ui.collectAsStateWithLifecycle()
    Tela("Avisos", onBack) { padding ->
        LazyColumn(
            Modifier.fillMaxSize().padding(padding),
            contentPadding = PaddingValues(14.dp),
            verticalArrangement = Arrangement.spacedBy(10.dp),
        ) {
            item {
                Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    Aviso(ui.erro)
                    if (ui.naoLidas > 0) OutlinedButton(onClick = viewModel::marcarTodos, modifier = Modifier.fillMaxWidth()) {
                        Text("Marcar todos como lidos")
                    }
                }
            }
            if (ui.itens.isEmpty() && ui.erro == null) item { Text("Nenhum aviso por enquanto.") }
            items(ui.itens, key = { it.id }) { a ->
                Surface(
                    color = if (a.lida) MaterialTheme.colorScheme.surface else MaterialTheme.colorScheme.primaryContainer,
                    shape = MaterialTheme.shapes.large, shadowElevation = 1.dp,
                    modifier = Modifier.fillMaxWidth().clickable {
                        if (!a.lida) viewModel.marcar(a.id)
                        onAbrir(a)
                    },
                ) {
                    Column(Modifier.padding(14.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                        Text(a.titulo, fontWeight = if (a.lida) FontWeight.Normal else FontWeight.Bold)
                        Text(a.texto, style = MaterialTheme.typography.bodySmall)
                        Text(quando(a.criadaEm), style = MaterialTheme.typography.labelSmall)
                    }
                }
            }
        }
    }
}
