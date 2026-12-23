package com.revix.feature.office

import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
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
import javax.inject.Inject

data class SuporteUi(
    val conversas: List<Conversa> = emptyList(),
    val aberta: Conversa? = null,
    val novaConversa: Boolean = false,
    val erro: String? = null,
)

@HiltViewModel
class SuporteViewModel @Inject constructor(
    private val office: OfficeApi,
    private val dispatchers: AppDispatchers,
) : ViewModel() {
    private val _ui = MutableStateFlow(SuporteUi())
    val ui = _ui.asStateFlow()

    init {
        viewModelScope.launch {
            while (true) {
                carregar()
                delay(30_000)
            }
        }
    }

    fun carregar() {
        viewModelScope.launch(dispatchers.io) {
            runCatching {
                val lista = safeApiCall { office.conversas() }
                val atual = _ui.value.aberta?.let { safeApiCall { office.conversa(it.id) } }
                lista to atual
            }.onSuccess { (lista, atual) -> _ui.update { it.copy(conversas = lista, aberta = atual ?: it.aberta, erro = null) } }
                .onFailure { e -> _ui.update { it.copy(erro = e.message ?: "Falha ao carregar o suporte.") } }
        }
    }

    fun abrir(id: Int) {
        viewModelScope.launch(dispatchers.io) {
            runCatching { safeApiCall { office.conversa(id) } }
                .onSuccess { c -> _ui.update { it.copy(aberta = c, erro = null) }; carregar() }
                .onFailure { e -> _ui.update { it.copy(erro = e.message) } }
        }
    }

    fun voltar(): Boolean {
        val u = _ui.value
        if (u.aberta == null && !u.novaConversa) return false
        _ui.update { it.copy(aberta = null, novaConversa = false, erro = null) }
        carregar()
        return true
    }

    fun iniciarNova() = _ui.update { it.copy(novaConversa = true, erro = null) }

    fun criar(assunto: String, categoria: String, texto: String) {
        viewModelScope.launch(dispatchers.io) {
            runCatching { safeApiCall { office.abrirConversa(NovaConversa(assunto.trim(), categoria, texto.trim())).close() } }
                .onSuccess { _ui.update { it.copy(novaConversa = false, erro = null) }; carregar() }
                .onFailure { e -> _ui.update { it.copy(erro = e.message ?: "Não foi possível enviar.") } }
        }
    }

    fun responder(texto: String, aoEnviar: () -> Unit) {
        val id = _ui.value.aberta?.id ?: return
        viewModelScope.launch(dispatchers.io) {
            runCatching { safeApiCall { office.responderConversa(id, NovaMensagem(texto.trim())).close() } }
                .onSuccess { aoEnviar(); carregar() }
                .onFailure { e -> _ui.update { it.copy(erro = e.message ?: "Não foi possível enviar.") } }
        }
    }
}

private val CATEGORIAS = listOf("duvida" to "Dúvida", "reclamacao" to "Reclamação")

@Composable
fun SuporteScreen(onBack: () -> Unit, viewModel: SuporteViewModel = hiltViewModel()) {
    val ui by viewModel.ui.collectAsStateWithLifecycle()
    val voltar = { if (!viewModel.voltar()) onBack() }
    androidx.activity.compose.BackHandler(enabled = ui.aberta != null || ui.novaConversa) { viewModel.voltar() }
    Tela(ui.aberta?.assunto ?: if (ui.novaConversa) "Nova conversa" else "Suporte", voltar) { padding ->
        Column(Modifier.fillMaxSize().padding(padding).padding(14.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
            Aviso(ui.erro)
            when {
                ui.novaConversa -> NovaConversaForm(viewModel::criar)
                ui.aberta != null -> Mensagens(ui.aberta!!, viewModel::responder)
                else -> Lista(ui.conversas, viewModel::iniciarNova, viewModel::abrir)
            }
        }
    }
}

@Composable
private fun Lista(conversas: List<Conversa>, onNova: () -> Unit, onAbrir: (Int) -> Unit) {
    Button(onClick = onNova, modifier = Modifier.fillMaxWidth()) { Text("Nova conversa") }
    if (conversas.isEmpty()) Text("Nenhuma conversa ainda. Abra uma para falar com a equipe da plataforma.")
    LazyColumn(verticalArrangement = Arrangement.spacedBy(8.dp)) {
        items(conversas, key = { it.id }) { c ->
            Surface(
                color = if (c.naoLida) MaterialTheme.colorScheme.primaryContainer else MaterialTheme.colorScheme.surface,
                shape = MaterialTheme.shapes.large, shadowElevation = 1.dp,
                modifier = Modifier.fillMaxWidth().clickable { onAbrir(c.id) },
            ) {
                Column(Modifier.padding(14.dp), verticalArrangement = Arrangement.spacedBy(3.dp)) {
                    Text(c.assunto, fontWeight = if (c.naoLida) FontWeight.Bold else FontWeight.Normal)
                    val cat = CATEGORIAS.firstOrNull { it.first == c.categoria }?.second ?: c.categoria
                    Text("$cat · ${if (c.status == "aberto") "Aberta" else "Resolvida"}" + if (c.naoLida) " · nova resposta" else "",
                        style = MaterialTheme.typography.labelMedium)
                }
            }
        }
    }
}

@Composable
private fun NovaConversaForm(onEnviar: (String, String, String) -> Unit) {
    var assunto by remember { mutableStateOf("") }
    var categoria by remember { mutableStateOf("duvida") }
    var texto by remember { mutableStateOf("") }
    Opcoes(CATEGORIAS, categoria) { categoria = it }
    Campo("Assunto", assunto, { assunto = it }, max = 120)
    Campo("Mensagem", texto, { texto = it }, linhas = 4, max = 2000)
    Button(onClick = { onEnviar(assunto, categoria, texto) }, enabled = assunto.isNotBlank() && texto.isNotBlank(),
        modifier = Modifier.fillMaxWidth()) { Text("Enviar") }
}

@Composable
private fun ColumnScope.Mensagens(c: Conversa, onResponder: (String, () -> Unit) -> Unit) {
    var texto by remember(c.id) { mutableStateOf("") }
    LazyColumn(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(8.dp)) {
        items(c.mensagens, key = { it.id }) { m ->
            val minha = m.autorTipo == "oficina"
            Row(Modifier.fillMaxWidth(), horizontalArrangement = if (minha) Arrangement.End else Arrangement.Start) {
                Surface(
                    color = if (minha) MaterialTheme.colorScheme.primaryContainer else MaterialTheme.colorScheme.surfaceVariant,
                    shape = MaterialTheme.shapes.large, modifier = Modifier.widthIn(max = 300.dp),
                ) {
                    Column(Modifier.padding(10.dp)) {
                        Text(if (minha) m.autor else "${m.autor} (suporte)", style = MaterialTheme.typography.labelSmall)
                        Text(m.texto)
                    }
                }
            }
        }
    }
    if (c.status == "aberto") {
        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            Campo("Resposta", texto, { texto = it }, Modifier.weight(1f), max = 2000)
            Button(onClick = { onResponder(texto) { texto = "" } }, enabled = texto.isNotBlank()) { Text("Enviar") }
        }
    } else {
        Text("Conversa resolvida. Abra uma nova se precisar de ajuda.")
    }
}

/** Faixa na tela inicial quando a assinatura está atrasada ou perto de vencer. */
@HiltViewModel
class AssinaturaViewModel @Inject constructor(
    private val office: OfficeApi,
    private val dispatchers: AppDispatchers,
) : ViewModel() {
    private val _ui = MutableStateFlow<Assinatura?>(null)
    val ui = _ui.asStateFlow()

    init {
        viewModelScope.launch(dispatchers.io) {
            runCatching { safeApiCall { office.assinatura() } }.onSuccess { a -> _ui.value = a }
        }
    }
}

@Composable
fun FaixaAssinatura(viewModel: AssinaturaViewModel = hiltViewModel()) {
    val a by viewModel.ui.collectAsStateWithLifecycle()
    val s = a ?: return
    val dias = s.diasParaVencer ?: 0
    val texto = when (s.situacao) {
        "ATRASADA" -> "Assinatura em atraso há ${-dias} dia(s). Fale com a plataforma para regularizar."
        "VENCE_EM_BREVE" -> "Sua assinatura vence em $dias dia(s)."
        else -> return
    }
    Surface(color = MaterialTheme.colorScheme.errorContainer, shape = MaterialTheme.shapes.medium) {
        Text(texto, Modifier.fillMaxWidth().padding(10.dp), color = MaterialTheme.colorScheme.onErrorContainer,
            style = MaterialTheme.typography.labelLarge)
    }
}
