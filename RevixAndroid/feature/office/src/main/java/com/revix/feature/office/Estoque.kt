package com.revix.feature.office

import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.unit.dp
import androidx.hilt.navigation.compose.hiltViewModel
import androidx.lifecycle.ViewModel
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.lifecycle.viewModelScope
import com.revix.core.common.AppDispatchers
import com.revix.core.network.safeApiCall
import com.revix.core.security.SessionManager
import dagger.hilt.android.lifecycle.HiltViewModel
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import kotlin.math.roundToLong
import javax.inject.Inject

data class EstoqueUi(
    val itens: List<EstoqueItem> = emptyList(),
    val ocupado: Boolean = false,
    val erro: String? = null,
    val mensagem: String? = null,
)

@HiltViewModel
class EstoqueViewModel @Inject constructor(
    private val office: OfficeApi,
    session: SessionManager,
    private val dispatchers: AppDispatchers,
) : ViewModel() {
    val podeMovimentar = session.snapshot()?.user?.permissions.orEmpty().contains("estoque.move")
    val podePrecos = session.snapshot()?.user?.permissions.orEmpty().contains("estoque.precos")
    private val _ui = MutableStateFlow(EstoqueUi())
    val ui = _ui.asStateFlow()

    init {
        carregar()
    }

    private fun executar(mensagem: String?, bloco: suspend () -> Unit) {
        if (_ui.value.ocupado) return
        _ui.update { it.copy(ocupado = true, erro = null, mensagem = null) }
        viewModelScope.launch(dispatchers.io) {
            runCatching { safeApiCall { bloco(); _ui.update { s -> s.copy(itens = office.estoqueItens()) } } }
                .onSuccess { _ui.update { it.copy(mensagem = mensagem) } }
                .onFailure { e -> _ui.update { it.copy(erro = e.message ?: "Falha na operação.") } }
            _ui.update { it.copy(ocupado = false) }
        }
    }

    fun carregar() = executar(null) {}

    fun movimentar(corpo: NovoMovimento) = executar(if (corpo.tipo == "SAIDA") "Saída registrada." else "Ajuste registrado.") {
        office.estoqueMovimento(corpo).close()
    }

    fun lancarNota(corpo: NovaNota) = executar("Nota fiscal lançada.") { office.estoqueNota(corpo).close() }
}

private sealed interface DialogoEstoque {
    data class Mover(val item: EstoqueItem) : DialogoEstoque
    data object Nota : DialogoEstoque
}

private fun quantidade(valor: Double): String = Formatos.editavel(valor)

@Composable
fun EstoqueScreen(onBack: () -> Unit, viewModel: EstoqueViewModel = hiltViewModel()) {
    val ui by viewModel.ui.collectAsStateWithLifecycle()
    var busca by rememberSaveable { mutableStateOf("") }
    var filtro by rememberSaveable { mutableStateOf("todos") }
    var dialogo by remember { mutableStateOf<DialogoEstoque?>(null) }
    val fechar = { dialogo = null }

    when (val d = dialogo) {
        is DialogoEstoque.Mover -> DialogoMovimento(d.item, fechar) { viewModel.movimentar(it); fechar() }
        DialogoEstoque.Nota -> DialogoNota(ui.itens.filter { it.ativo }, fechar) { viewModel.lancarNota(it); fechar() }
        null -> Unit
    }

    val visiveis = ui.itens.filter { item ->
        (busca.isBlank() || item.nome.contains(busca, true) || item.codigo.contains(busca, true)) &&
            (filtro == "todos" || (item.ativo && item.minimo > 0 && item.saldo <= item.minimo))
    }

    Tela("Estoque", onBack) { padding ->
        LazyColumn(
            Modifier.fillMaxSize().padding(padding),
            contentPadding = PaddingValues(14.dp),
            verticalArrangement = Arrangement.spacedBy(10.dp),
        ) {
            item {
                Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    if (ui.ocupado) LinearProgressIndicator(Modifier.fillMaxWidth())
                    Aviso(ui.erro, ui.mensagem)
                    if (ui.erro != null) OutlinedButton(onClick = { viewModel.carregar() }) { Text("Tentar novamente") }
                    if (viewModel.podePrecos) Button(
                        onClick = { dialogo = DialogoEstoque.Nota }, enabled = !ui.ocupado,
                        modifier = Modifier.fillMaxWidth(),
                    ) { Text("Lançar nota fiscal") }
                    Campo("Buscar por nome ou código", busca, { busca = it })
                    Opcoes(listOf("todos" to "Todos", "minimo" to "No mínimo ou abaixo"), filtro) { filtro = it }
                }
            }
            if (visiveis.isEmpty() && !ui.ocupado) item { Text("Nenhum item encontrado.") }
            items(visiveis, key = { it.id }) { item ->
                val baixo = item.ativo && item.minimo > 0 && item.saldo <= item.minimo
                Cartao("${item.codigo} · ${item.nome}") {
                    Text(
                        "Saldo: ${quantidade(item.saldo)} ${item.unidade}" + if (item.minimo > 0) " (mínimo ${quantidade(item.minimo)})" else "",
                        color = if (baixo) MaterialTheme.colorScheme.error else MaterialTheme.colorScheme.onSurface,
                        fontWeight = if (baixo) FontWeight.Bold else FontWeight.Normal,
                    )
                    if (item.precoCompra != null && item.precoVenda != null) {
                        Text("Compra ${Formatos.moeda(item.precoCompra)} · Venda ${Formatos.moeda(item.precoVenda)}",
                            style = MaterialTheme.typography.bodySmall)
                    }
                    if (!item.ativo) Text("Inativo", style = MaterialTheme.typography.bodySmall)
                    if (viewModel.podeMovimentar && item.ativo) {
                        OutlinedButton(onClick = { dialogo = DialogoEstoque.Mover(item) }, enabled = !ui.ocupado) { Text("Saída / ajuste") }
                    }
                }
            }
        }
    }
}

@Composable
private fun DialogoMovimento(item: EstoqueItem, onFechar: () -> Unit, onOk: (NovoMovimento) -> Unit) {
    var tipo by remember { mutableStateOf("SAIDA") }
    var qtd by remember { mutableStateOf("") }
    var motivo by remember { mutableStateOf("") }
    var os by remember { mutableStateOf("") }
    val q = Formatos.numero(qtd)
    AlertDialog(
        onDismissRequest = onFechar,
        title = { Text("${item.codigo} · ${item.nome}") },
        text = {
            Column(Modifier.verticalScroll(rememberScrollState()), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                Text("Saldo atual: ${quantidade(item.saldo)} ${item.unidade}")
                Opcoes(listOf("SAIDA" to "Saída", "AJUSTE" to "Ajuste (contagem)"), tipo) { tipo = it }
                Campo(if (tipo == "SAIDA") "Quantidade que saiu" else "Quantidade contada", qtd, { qtd = it },
                    teclado = KeyboardType.Decimal, max = 12)
                Campo("Motivo", motivo, { motivo = it }, max = 300)
                Campo("Nº da OS (opcional)", os, { os = it }, max = 20)
            }
        },
        confirmButton = {
            TextButton(
                onClick = { onOk(NovoMovimento(item.id, tipo, q!!, motivo.trim(), os.trim())) },
                enabled = q != null && q >= 0 && (tipo == "AJUSTE" || q > 0) && motivo.isNotBlank(),
            ) { Text("Salvar") }
        },
        dismissButton = { TextButton(onClick = onFechar) { Text("Cancelar") } },
    )
}

private class LinhaNota(item: EstoqueItem? = null, qtd: String = "1", preco: String = "") {
    var item by mutableStateOf(item)
    var qtd by mutableStateOf(qtd)
    var preco by mutableStateOf(preco)
}

@Composable
private fun DialogoNota(itens: List<EstoqueItem>, onFechar: () -> Unit, onOk: (NovaNota) -> Unit) {
    var fornecedor by remember { mutableStateOf("") }
    var numero by remember { mutableStateOf("") }
    var serie by remember { mutableStateOf("") }
    var emissao by remember { mutableStateOf(Formatos.hoje()) }
    val linhas = remember { mutableStateListOf(LinhaNota()) }
    val centavos = linhas.map { l ->
        val q = Formatos.numero(l.qtd)
        val p = Formatos.numero(l.preco)
        if (q != null && p != null) (q * p * 100).roundToLong() else 0L
    }
    val total = centavos.sum() / 100.0
    val valido = fornecedor.isNotBlank() && numero.isNotBlank() && emissao.length >= 8 && linhas.isNotEmpty() &&
        linhas.all { it.item != null && (Formatos.numero(it.qtd) ?: 0.0) > 0 && Formatos.numero(it.preco) != null }
    AlertDialog(
        onDismissRequest = onFechar,
        title = { Text("Entrada de nota fiscal") },
        text = {
            Column(Modifier.verticalScroll(rememberScrollState()), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                Campo("Fornecedor", fornecedor, { fornecedor = it })
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    Campo("Número", numero, { numero = it }, Modifier.weight(2f), max = 40)
                    Campo("Série", serie, { serie = it }, Modifier.weight(1f), max = 10)
                }
                Campo("Emissão (dd/mm/aaaa)", emissao, { emissao = it }, max = 10)
                linhas.forEachIndexed { n, l ->
                    var aberto by remember { mutableStateOf(false) }
                    Cartao("Item ${n + 1}") {
                        Box {
                            OutlinedButton(onClick = { aberto = true }, modifier = Modifier.fillMaxWidth()) {
                                Text(l.item?.let { "${it.codigo} · ${it.nome}" } ?: "Escolher item", maxLines = 1)
                            }
                            DropdownMenu(expanded = aberto, onDismissRequest = { aberto = false }) {
                                itens.forEach { it2 ->
                                    DropdownMenuItem(
                                        text = { Text("${it2.codigo} · ${it2.nome}") },
                                        onClick = {
                                            l.item = it2
                                            if (l.preco.isBlank() && (it2.precoCompra ?: 0.0) > 0) l.preco = Formatos.editavel(it2.precoCompra!!)
                                            aberto = false
                                        },
                                    )
                                }
                            }
                        }
                        Row(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalAlignment = Alignment.CenterVertically) {
                            Campo("Qtd", l.qtd, { l.qtd = it }, Modifier.weight(1f), teclado = KeyboardType.Decimal, max = 12)
                            Campo("Preço de compra (R$)", l.preco, { l.preco = it }, Modifier.weight(2f), teclado = KeyboardType.Decimal, max = 12)
                        }
                        if (linhas.size > 1) TextButton(onClick = { linhas.removeAt(n) }) { Text("Remover item") }
                    }
                }
                OutlinedButton(onClick = { linhas.add(LinhaNota()) }, modifier = Modifier.fillMaxWidth()) { Text("Adicionar item") }
                Text("Total da nota: ${Formatos.moeda(total)}", fontWeight = FontWeight.Bold)
            }
        },
        confirmButton = {
            TextButton(
                enabled = valido,
                onClick = {
                    onOk(
                        NovaNota(
                            fornecedor.trim(), numero.trim(), serie.trim(), emissao.trim(), Formatos.hoje(), total,
                            linhas.map { NotaItem(it.item!!.id, Formatos.numero(it.qtd)!!, Formatos.numero(it.preco)!!) },
                        ),
                    )
                },
            ) { Text("Lançar") }
        },
        dismissButton = { TextButton(onClick = onFechar) { Text("Cancelar") } },
    )
}
