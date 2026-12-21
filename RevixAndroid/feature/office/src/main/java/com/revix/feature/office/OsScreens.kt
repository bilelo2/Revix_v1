package com.revix.feature.office

import androidx.activity.compose.BackHandler
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.unit.dp
import androidx.hilt.navigation.compose.hiltViewModel
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.revix.feature.work.PhotoItem
import com.revix.feature.work.PhotoViewer

private val STATUS = listOf("ORÇAMENTO", "APROVADO", "EM EXECUÇÃO", "AGUARDANDO PEÇA", "PRONTO", "FINALIZADA")

@Composable
fun OsScreen(
    onBack: () -> Unit,
    onEditar: (String) -> Unit,
    onChecklist: (String) -> Unit,
    viewModel: OsViewModel = hiltViewModel(),
) {
    val ui by viewModel.ui.collectAsStateWithLifecycle()
    val context = LocalContext.current
    var visor by remember { mutableStateOf<Int?>(null) }
    // Recarrega ao voltar da edição.
    LaunchedEffect(Unit) { viewModel.carregar() }
    ui.documento?.let { (nome, html) ->
        LaunchedEffect(html) {
            imprimirHtml(context, html, nome)
            viewModel.documentoEntregue()
        }
    }
    val fotos = ui.os?.fotos.orEmpty().map { PhotoItem.Remote(it) }
    visor?.let {
        PhotoViewer(fotos, it, viewModel.photoLoader, onClose = { visor = null },
            onRemove = if (viewModel.podeEditar) viewModel::removerFoto else null)
    }

    Tela("OS ${viewModel.numero}", onBack) { padding ->
        LazyColumn(
            Modifier.fillMaxSize().padding(padding),
            contentPadding = PaddingValues(14.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp),
        ) {
            item {
                Column {
                    if (ui.ocupado) LinearProgressIndicator(Modifier.fillMaxWidth())
                    Aviso(ui.erro)
                    if (ui.erro != null) OutlinedButton(onClick = viewModel::carregar) { Text("Tentar novamente") }
                }
            }
            val os = ui.os ?: return@LazyColumn
            item {
                Cartao(os.status) {
                    Text(os.clienteNome, style = MaterialTheme.typography.titleLarge)
                    if (os.clienteTel.isNotBlank()) Text(os.clienteTel)
                    Text(listOf(os.veicMarca, os.veicModelo, os.veicPlaca, os.veicCor).filter(String::isNotBlank).joinToString(" · "))
                    if (os.veicKm.isNotBlank()) Text("${os.veicKm} km")
                    Text("Aberta em ${Formatos.dataBr(os.data)}", style = MaterialTheme.typography.bodySmall)
                }
            }
            item {
                Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    Button(onClick = { onChecklist(os.numero) }, modifier = Modifier.fillMaxWidth()) { Text("Checklist de inspeção") }
                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        if (viewModel.podeEditar) {
                            OutlinedButton(onClick = { onEditar(os.numero) }, modifier = Modifier.weight(1f)) { Text("Editar") }
                        }
                        OutlinedButton(onClick = viewModel::imprimir, enabled = !ui.ocupado, modifier = Modifier.weight(1f)) { Text("Imprimir") }
                    }
                }
            }
            if (os.defeito.isNotBlank() || os.diagnostico.isNotBlank() || os.observacoes.isNotBlank()) item {
                Cartao("Relato e diagnóstico") {
                    if (os.defeito.isNotBlank()) Text("Defeito: ${os.defeito}")
                    if (os.diagnostico.isNotBlank()) Text("Diagnóstico: ${os.diagnostico}")
                    if (os.observacoes.isNotBlank()) Text("Observações: ${os.observacoes}")
                }
            }
            item {
                Cartao("Orçamento") {
                    listOf("Peças" to os.pecas, "Serviços" to os.servicos).forEach { (titulo, linhas) ->
                        if (linhas.isNotEmpty()) {
                            Text(titulo, fontWeight = FontWeight.Bold)
                            linhas.forEach {
                                Row {
                                    Text("${Formatos.editavel(it.qtd)} × ${it.descricao}", Modifier.weight(1f))
                                    Text(Formatos.moeda(it.qtd * it.valorUnitario))
                                }
                            }
                        }
                    }
                    HorizontalDivider()
                    Text("Total: ${Formatos.moeda(os.total)}", style = MaterialTheme.typography.titleLarge)
                }
            }
            if (fotos.isNotEmpty()) item {
                OutlinedButton(onClick = { visor = 0 }, modifier = Modifier.fillMaxWidth()) { Text("Ver fotos (${fotos.size})") }
            }
        }
    }
}

@Composable
fun OsFormScreen(onBack: () -> Unit, onSalvo: (String) -> Unit, viewModel: OsFormViewModel = hiltViewModel()) {
    val f by viewModel.ui.collectAsStateWithLifecycle()
    var confirmarSaida by remember { mutableStateOf(false) }
    f.salvo?.let { LaunchedEffect(it) { onSalvo(it) } }
    BackHandler { confirmarSaida = true }
    if (confirmarSaida) {
        AlertDialog(
            onDismissRequest = { confirmarSaida = false },
            title = { Text("Sair sem salvar?") },
            confirmButton = { TextButton(onClick = onBack) { Text("Sair") } },
            dismissButton = { TextButton(onClick = { confirmarSaida = false }) { Text("Continuar") } },
        )
    }
    val editavel = f.carregado && !f.ocupado

    Tela(
        titulo = if (viewModel.numero.isBlank()) "Nova OS" else "Editar OS ${viewModel.numero}",
        onBack = { confirmarSaida = true },
        rodape = {
            Surface(color = MaterialTheme.colorScheme.surface, shadowElevation = 8.dp) {
                Column(Modifier.fillMaxWidth().padding(12.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                    Aviso(f.erro)
                    Button(onClick = viewModel::salvar, enabled = editavel, modifier = Modifier.fillMaxWidth().heightIn(min = 48.dp)) {
                        Text(if (f.ocupado) "Aguarde..." else "Salvar OS")
                    }
                }
            }
        },
    ) { padding ->
        LazyColumn(
            Modifier.fillMaxSize().padding(padding).imePadding(),
            contentPadding = PaddingValues(14.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp),
        ) {
            if (!f.carregado) {
                item {
                    if (f.ocupado) LinearProgressIndicator(Modifier.fillMaxWidth())
                    else OutlinedButton(onClick = { viewModel.carregar() }) { Text("Tentar novamente") }
                }
                return@LazyColumn
            }
            item {
                Cartao("Cliente") {
                    Campo("Nome", f.clienteNome, { v -> viewModel.mudar { it.copy(clienteNome = v) } }, habilitado = editavel)
                    Campo("Telefone", f.clienteTel, { v -> viewModel.mudar { it.copy(clienteTel = v) } }, habilitado = editavel, teclado = KeyboardType.Phone, max = 40)
                }
            }
            item {
                Cartao("Veículo") {
                    Campo("Marca", f.marca, { v -> viewModel.mudar { it.copy(marca = v) } }, habilitado = editavel)
                    Campo("Modelo", f.modelo, { v -> viewModel.mudar { it.copy(modelo = v) } }, habilitado = editavel)
                    Campo("Placa", f.placa, { v -> viewModel.mudar { it.copy(placa = v.uppercase()) } }, habilitado = editavel, max = 8)
                    Campo("Cor", f.cor, { v -> viewModel.mudar { it.copy(cor = v) } }, habilitado = editavel, max = 60)
                    Campo("Km", f.km, { v -> viewModel.mudar { it.copy(km = v) } }, habilitado = editavel, teclado = KeyboardType.Number, max = 20)
                }
            }
            item {
                Cartao("Serviço") {
                    val opcoes = STATUS.filter { it != "FINALIZADA" || viewModel.podeFinalizar || f.status == it }
                    Opcoes(opcoes.map { it to it }, f.status, editavel) { v -> viewModel.mudar { it.copy(status = v) } }
                    Campo("Defeito relatado", f.defeito, { v -> viewModel.mudar { it.copy(defeito = v) } }, habilitado = editavel, linhas = 3, max = 5000)
                    Campo("Diagnóstico", f.diagnostico, { v -> viewModel.mudar { it.copy(diagnostico = v) } }, habilitado = editavel, linhas = 3, max = 5000)
                    Campo("Observações", f.observacoes, { v -> viewModel.mudar { it.copy(observacoes = v) } }, habilitado = editavel, linhas = 2, max = 5000)
                }
            }
            item { Linhas("Peças", f.pecas, editavel) { novas -> viewModel.mudar { it.copy(pecas = novas) } } }
            item { Linhas("Serviços", f.servicos, editavel) { novas -> viewModel.mudar { it.copy(servicos = novas) } } }
            item {
                Cartao("Desconto e total") {
                    Opcoes(listOf("valor" to "R$", "percentual" to "%"), f.descontoTipo, editavel) { v -> viewModel.mudar { it.copy(descontoTipo = v) } }
                    Campo("Desconto", f.desconto, { v -> viewModel.mudar { it.copy(desconto = v) } }, habilitado = editavel, teclado = KeyboardType.Decimal, max = 12)
                    val total = Formatos.total(
                        linhasValidas(f.pecas).orEmpty(), linhasValidas(f.servicos).orEmpty(),
                        f.descontoTipo, Formatos.numero(f.desconto) ?: 0.0,
                    )
                    Text("Total: ${Formatos.moeda(total)}", style = MaterialTheme.typography.titleLarge)
                }
            }
        }
    }
}

@Composable
private fun Linhas(titulo: String, linhas: List<LinhaForm>, habilitado: Boolean, onChange: (List<LinhaForm>) -> Unit) {
    Cartao(titulo) {
        linhas.forEachIndexed { n, linha ->
            fun trocar(novo: LinhaForm) = onChange(linhas.mapIndexed { i, atual -> if (i == n) novo else atual })
            Campo("Descrição", linha.descricao, { trocar(linha.copy(descricao = it)) }, habilitado = habilitado)
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalAlignment = Alignment.CenterVertically) {
                Campo("Qtd", linha.qtd, { trocar(linha.copy(qtd = it)) }, Modifier.weight(1f), habilitado, teclado = KeyboardType.Decimal, max = 8)
                Campo("Valor (R$)", linha.valor, { trocar(linha.copy(valor = it)) }, Modifier.weight(2f), habilitado, teclado = KeyboardType.Decimal, max = 12)
                TextButton(enabled = habilitado, onClick = { onChange(linhas.filterIndexed { i, _ -> i != n }) }) { Text("Remover") }
            }
            HorizontalDivider()
        }
        OutlinedButton(enabled = habilitado && linhas.size < 200, onClick = { onChange(linhas + LinhaForm()) }) { Text("Adicionar") }
    }
}
