package com.revix.feature.office

import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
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
import java.util.UUID
import javax.inject.Inject

private val ENTRADAS = listOf("Serviço Avulso", "Venda de Peça Balcão", "Rendimento / Aporte", "Outras Entradas")
private val SAIDAS = listOf(
    "Peças / Insumos", "Ferramentas / Equipamentos", "Impostos/Tributos", "Água / Luz / Internet",
    "Aluguel", "Salários / Comissões", "Outros Custos",
)
private val CATEGORIAS_CONTA = listOf(
    "Outros", "Aluguel", "Fornecedores", "Peças", "Água", "Energia", "Internet", "Tributos", "Salários", "Financiamentos",
)
private val METODOS = listOf("Pix", "Dinheiro", "Cartão de crédito", "Cartão de débito", "Transferência", "Boleto")

data class FinanceUi(
    val resumo: Resumo = Resumo(),
    val lancamentos: List<Lancamento> = emptyList(),
    val recebimentos: List<Recebimento> = emptyList(),
    val contas: List<Conta> = emptyList(),
    val ordens: List<OsCompleta> = emptyList(),
    val ocupado: Boolean = false,
    val erro: String? = null,
    val mensagem: String? = null,
)

@HiltViewModel
class FinanceViewModel @Inject constructor(
    private val office: OfficeApi,
    session: SessionManager,
    private val dispatchers: AppDispatchers,
) : ViewModel() {
    val podeEditar = session.snapshot()?.user?.permissions.orEmpty().contains("finance.write")
    private val _ui = MutableStateFlow(FinanceUi())
    val ui = _ui.asStateFlow()

    init {
        carregar()
    }

    private suspend fun ler() {
        val resumo = office.resumo().summary
        val lancamentos = office.lancamentos()
        val recebimentos = office.recebimentos()
        val contas = office.contas()
        val ordens = office.ordens().items
        _ui.update {
            it.copy(resumo = resumo, lancamentos = lancamentos, recebimentos = recebimentos, contas = contas, ordens = ordens)
        }
    }

    private fun executar(mensagem: String?, bloco: suspend () -> Unit) {
        if (_ui.value.ocupado) return
        _ui.update { it.copy(ocupado = true, erro = null, mensagem = null) }
        viewModelScope.launch(dispatchers.io) {
            runCatching { safeApiCall { bloco(); ler() } }
                .onSuccess { _ui.update { it.copy(mensagem = mensagem) } }
                .onFailure { e -> _ui.update { it.copy(erro = e.message ?: "Falha na operação.") } }
            _ui.update { it.copy(ocupado = false) }
        }
    }

    fun carregar() = executar(null) {}

    fun receber(numero: String, valor: Double, metodo: String, chave: String) = executar("Recebimento registrado.") {
        office.receber(NovoRecebimento(numero, valor, Formatos.hoje(), metodo, chave)).close()
    }

    fun lancar(tipo: String, categoria: String, descricao: String, valor: Double) = executar("Lançamento registrado.") {
        office.lancar(NovoLancamento(tipo, categoria, descricao, valor, Formatos.hoje())).close()
    }

    fun excluirLancamento(id: Int) = executar("Movimentação excluída.") { office.excluirLancamento(id).close() }

    fun criarConta(conta: NovaConta) = executar("Conta cadastrada.") { office.criarConta(conta).close() }
    fun pagar(id: Int) = executar("Conta marcada como paga.") { office.pagarConta(id, Baixa(Formatos.hoje())).close() }
    fun excluir(id: Int) = executar("Conta excluída.") { office.excluirConta(id).close() }
}

private sealed interface Dialogo {
    data class Receber(val os: OsCompleta, val saldo: Double) : Dialogo
    data object Lancar : Dialogo
    data object NovaContaAPagar : Dialogo
    data class Pagar(val conta: Conta) : Dialogo
    data class Excluir(val conta: Conta) : Dialogo
    data class ExcluirLancamento(val lancamento: Lancamento) : Dialogo
}

@Composable
fun FinanceScreen(onBack: () -> Unit, viewModel: FinanceViewModel = hiltViewModel()) {
    val ui by viewModel.ui.collectAsStateWithLifecycle()
    var aba by rememberSaveable { mutableStateOf("resumo") }
    var dialogo by remember { mutableStateOf<Dialogo?>(null) }
    val fechar = { dialogo = null }

    when (val d = dialogo) {
        is Dialogo.Receber -> DialogoReceber(d, fechar) { valor, metodo, chave ->
            viewModel.receber(d.os.numero, valor, metodo, chave)
            fechar()
        }
        Dialogo.Lancar -> DialogoLancar(fechar) { tipo, categoria, descricao, valor ->
            viewModel.lancar(tipo, categoria, descricao, valor)
            fechar()
        }
        Dialogo.NovaContaAPagar -> DialogoConta(fechar) {
            viewModel.criarConta(it)
            fechar()
        }
        is Dialogo.Pagar -> Confirmar("Marcar como paga?", "${d.conta.descricao} · ${Formatos.moeda(d.conta.valor)}", fechar) {
            viewModel.pagar(d.conta.id)
            fechar()
        }
        is Dialogo.Excluir -> Confirmar(
            "Excluir conta?", "${d.conta.descricao} · ${Formatos.moeda(d.conta.valor)}. Não dá para desfazer.", fechar,
        ) {
            viewModel.excluir(d.conta.id)
            fechar()
        }
        is Dialogo.ExcluirLancamento -> Confirmar(
            "Excluir movimentação?",
            "${d.lancamento.categoria} · ${Formatos.moeda(d.lancamento.valor)} em ${Formatos.dataBr(d.lancamento.data)}. Ela sai das somas e dos relatórios.",
            fechar,
        ) {
            viewModel.excluirLancamento(d.lancamento.id)
            fechar()
        }
        null -> Unit
    }

    Tela("Financeiro", onBack) { padding ->
        LazyColumn(
            Modifier.fillMaxSize().padding(padding),
            contentPadding = PaddingValues(14.dp),
            verticalArrangement = Arrangement.spacedBy(10.dp),
        ) {
            item {
                Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    Opcoes(listOf("resumo" to "Caixa", "receber" to "A receber", "pagar" to "A pagar"), aba) { aba = it }
                    if (ui.ocupado) LinearProgressIndicator(Modifier.fillMaxWidth())
                    Aviso(ui.erro, ui.mensagem)
                    if (ui.erro != null) OutlinedButton(onClick = { viewModel.carregar() }) { Text("Tentar novamente") }
                }
            }
            when (aba) {
                "resumo" -> {
                    item {
                        Cartao("Resumo") {
                            val r = ui.resumo
                            listOf(
                                (if (r.saldo < 0) "Prejuízo acumulado" else "Saldo do caixa") to Math.abs(r.saldo),
                                "Recebido de OS" to r.recebido,
                                "Outras entradas" to r.outrasEntradas, "Custos" to r.custos,
                                "Tributos" to r.tributos, "A receber" to r.aReceber,
                            ).forEach { (nome, valor) ->
                                Row {
                                    Text(nome, Modifier.weight(1f))
                                    Text(
                                        Formatos.moeda(valor), fontWeight = FontWeight.Bold,
                                        color = if (nome == "Prejuízo acumulado") MaterialTheme.colorScheme.error
                                        else MaterialTheme.colorScheme.onSurface,
                                    )
                                }
                            }
                        }
                    }
                    if (viewModel.podeEditar) item {
                        Button(onClick = { dialogo = Dialogo.Lancar }, modifier = Modifier.fillMaxWidth()) { Text("Novo lançamento") }
                    }
                    items(ui.lancamentos, key = { "l" + it.id }) { l ->
                        Cartao {
                            Row {
                                Column(Modifier.weight(1f)) {
                                    Text(l.categoria, fontWeight = FontWeight.Bold)
                                    Text(
                                        listOf(Formatos.dataBr(l.data), l.descricao).filter(String::isNotBlank).joinToString(" · "),
                                        style = MaterialTheme.typography.bodySmall,
                                    )
                                }
                                Text((if (l.tipo == "ENTRADA") "+ " else "− ") + Formatos.moeda(l.valor))
                            }
                            if (viewModel.podeEditar) TextButton(
                                onClick = { dialogo = Dialogo.ExcluirLancamento(l) }, enabled = !ui.ocupado,
                            ) { Text("Excluir movimentação") }
                        }
                    }
                }
                "receber" -> {
                    val pendentes = ui.ordens.filter { it.status != "ORÇAMENTO" }
                        .map { it to Formatos.saldo(it, ui.recebimentos) }.filter { it.second > 0 }
                    if (pendentes.isEmpty()) item { Text("Nada a receber.") }
                    items(pendentes, key = { "r" + it.first.numero }) { (os, saldo) ->
                        Cartao("OS ${os.numero} · ${os.clienteNome}") {
                            Text("Total ${Formatos.moeda(os.total)} · Falta ${Formatos.moeda(saldo)}")
                            if (viewModel.podeEditar) {
                                Button(onClick = { dialogo = Dialogo.Receber(os, saldo) }, enabled = !ui.ocupado) { Text("Receber") }
                            }
                        }
                    }
                }
                else -> {
                    if (viewModel.podeEditar) item {
                        Button(onClick = { dialogo = Dialogo.NovaContaAPagar }, modifier = Modifier.fillMaxWidth()) {
                            Text("Nova conta a pagar")
                        }
                    }
                    if (ui.contas.isEmpty()) item { Text("Nenhuma conta cadastrada.") }
                    items(ui.contas, key = { "c" + it.id }) { conta ->
                        Cartao(conta.descricao) {
                            Text("${Formatos.moeda(conta.valor)} · vence ${Formatos.dataBr(conta.vencimento)}")
                            Text(
                                when (conta.situacao) {
                                    "PAGO" -> "Paga"
                                    "VENCIDO" -> "Vencida"
                                    "VENCE_HOJE" -> "Vence hoje"
                                    else -> "A vencer"
                                },
                                color = if (conta.situacao == "VENCIDO") MaterialTheme.colorScheme.error
                                else MaterialTheme.colorScheme.onSurfaceVariant,
                            )
                            if (viewModel.podeEditar) Row(
                                horizontalArrangement = Arrangement.spacedBy(8.dp),
                                verticalAlignment = Alignment.CenterVertically,
                            ) {
                                if (conta.situacao != "PAGO") {
                                    Button(onClick = { dialogo = Dialogo.Pagar(conta) }, enabled = !ui.ocupado) { Text("Pagar") }
                                }
                                TextButton(onClick = { dialogo = Dialogo.Excluir(conta) }, enabled = !ui.ocupado) { Text("Excluir") }
                            }
                        }
                    }
                }
            }
        }
    }
}

@Composable
private fun Confirmar(titulo: String, texto: String, onFechar: () -> Unit, onOk: () -> Unit) {
    AlertDialog(
        onDismissRequest = onFechar, title = { Text(titulo) }, text = { Text(texto) },
        confirmButton = { TextButton(onClick = onOk) { Text("Confirmar") } },
        dismissButton = { TextButton(onClick = onFechar) { Text("Cancelar") } },
    )
}

@Composable
private fun Formulario(
    titulo: String,
    valido: Boolean,
    onFechar: () -> Unit,
    onOk: () -> Unit,
    campos: @Composable ColumnScope.() -> Unit,
) {
    AlertDialog(
        onDismissRequest = onFechar, title = { Text(titulo) },
        text = { Column(verticalArrangement = Arrangement.spacedBy(8.dp), content = campos) },
        confirmButton = { TextButton(onClick = onOk, enabled = valido) { Text("Salvar") } },
        dismissButton = { TextButton(onClick = onFechar) { Text("Cancelar") } },
    )
}

@Composable
private fun DialogoReceber(d: Dialogo.Receber, onFechar: () -> Unit, onOk: (Double, String, String) -> Unit) {
    var valor by remember { mutableStateOf(Formatos.editavel(d.saldo)) }
    var metodo by remember { mutableStateOf(METODOS.first()) }
    // Mesma chave enquanto o diálogo estiver aberto: reenvio não lança duas vezes.
    val chave = remember { UUID.randomUUID().toString() }
    val v = Formatos.numero(valor)
    Formulario("Receber OS ${d.os.numero}", v != null && v > 0 && v <= d.saldo + 0.005, onFechar, { onOk(v!!, metodo, chave) }) {
        Campo("Valor (R$)", valor, { valor = it }, teclado = KeyboardType.Decimal, max = 12)
        Opcoes(METODOS.map { it to it }, metodo) { metodo = it }
    }
}

@Composable
private fun DialogoLancar(onFechar: () -> Unit, onOk: (String, String, String, Double) -> Unit) {
    var tipo by remember { mutableStateOf("SAÍDA") }
    var categoria by remember { mutableStateOf("") }
    var descricao by remember { mutableStateOf("") }
    var valor by remember { mutableStateOf("") }
    val v = Formatos.numero(valor)
    val categorias = if (tipo == "ENTRADA") ENTRADAS else SAIDAS
    Formulario("Novo lançamento", categoria in categorias && v != null && v > 0, onFechar, { onOk(tipo, categoria, descricao, v!!) }) {
        Opcoes(listOf("ENTRADA" to "Entrada", "SAÍDA" to "Saída"), tipo) { tipo = it }
        Opcoes(categorias.map { it to it }, categoria) { categoria = it }
        Campo("Descrição", descricao, { descricao = it })
        Campo("Valor (R$)", valor, { valor = it }, teclado = KeyboardType.Decimal, max = 12)
    }
}

@Composable
private fun DialogoConta(onFechar: () -> Unit, onOk: (NovaConta) -> Unit) {
    var descricao by remember { mutableStateOf("") }
    var favorecido by remember { mutableStateOf("") }
    var categoria by remember { mutableStateOf("Outros") }
    var valor by remember { mutableStateOf("") }
    var vencimento by remember { mutableStateOf(Formatos.hoje()) }
    val v = Formatos.numero(valor)
    Formulario(
        "Nova conta a pagar", descricao.isNotBlank() && v != null && v > 0 && vencimento.length >= 8, onFechar,
        { onOk(NovaConta(descricao.trim(), favorecido.trim(), categoria, v!!, vencimento.trim())) },
    ) {
        Campo("Descrição", descricao, { descricao = it }, max = 180)
        Campo("Favorecido", favorecido, { favorecido = it }, max = 180)
        Opcoes(CATEGORIAS_CONTA.map { it to it }, categoria) { categoria = it }
        Campo("Valor (R$)", valor, { valor = it }, teclado = KeyboardType.Decimal, max = 12)
        Campo("Vencimento (dd/mm/aaaa)", vencimento, { vencimento = it }, max = 10)
    }
}
