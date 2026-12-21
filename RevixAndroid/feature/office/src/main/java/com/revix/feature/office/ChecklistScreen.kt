package com.revix.feature.office

import androidx.activity.compose.BackHandler
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.unit.dp
import androidx.hilt.navigation.compose.hiltViewModel
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.revix.feature.work.PhotoItem
import com.revix.feature.work.PhotoViewer
import com.revix.feature.work.rememberPhotoBitmap

private val ESTADOS = listOf("C", "A", "R", "NA", "NV")
private val COR_ESTADO = mapOf(
    "C" to Color(0xFF0F6C3D), "A" to Color(0xFF855410), "R" to Color(0xFFB3161D),
    "NA" to Color(0xFF4A586B), "NV" to Color(0xFF4A586B),
)
private val MEDICOES = listOf("sulco" to "Sulco do pneu (mm)", "pressao" to "Pressão (psi)", "pastilha" to "Pastilha (mm)", "disco" to "Disco (mm)")
private val RODAS = listOf("DE", "DD", "TE", "TD")

private fun <T> List<T>.trocar(indice: Int, novo: T) = mapIndexed { i, atual -> if (i == indice) novo else atual }

@Composable
fun ChecklistScreen(onBack: () -> Unit, viewModel: ChecklistViewModel = hiltViewModel()) {
    val ui by viewModel.ui.collectAsStateWithLifecycle()
    val context = LocalContext.current
    val dados = ui.dados
    val edita = viewModel.podeEditar && !ui.ocupado
    var aberta by rememberSaveable { mutableStateOf("") }
    var tipoFoto by rememberSaveable { mutableStateOf("entrada") }
    var confirmarSaida by remember { mutableStateOf(false) }
    var orcar by remember { mutableStateOf<String?>(null) }
    var visor by remember { mutableStateOf<Int?>(null) }

    val camera = rememberLauncherForActivityResult(ActivityResultContracts.TakePicture()) { viewModel.capturaConcluida(it, tipoFoto) }
    val galeria = rememberLauncherForActivityResult(ActivityResultContracts.GetContent()) { uri -> if (uri != null) viewModel.daGaleria(uri, tipoFoto) }

    ui.documento?.let { (nome, html) ->
        LaunchedEffect(html) {
            imprimirHtml(context, html, nome)
            viewModel.documentoEntregue()
        }
    }
    val sair = { if (ui.alterado) confirmarSaida = true else onBack() }
    BackHandler(onBack = sair)
    if (confirmarSaida) {
        AlertDialog(
            onDismissRequest = { confirmarSaida = false },
            title = { Text("Sair sem salvar?") },
            text = { Text("Há alterações no checklist que ainda não foram salvas.") },
            confirmButton = { TextButton(onClick = onBack) { Text("Sair") } },
            dismissButton = { TextButton(onClick = { confirmarSaida = false }) { Text("Continuar") } },
        )
    }
    orcar?.let { nome ->
        DialogoOrcamento(nome, onFechar = { orcar = null }) { descricao, peca, qtd, valor ->
            viewModel.orcar(descricao, peca, qtd, valor)
            orcar = null
        }
    }
    val fotos = dados.fotos.map { PhotoItem.Remote(it.ident) }
    visor?.let { PhotoViewer(fotos, it, viewModel.photoLoader, onClose = { visor = null }) }

    Tela(
        titulo = "Checklist · OS ${viewModel.numero}",
        onBack = sair,
        rodape = {
            if (ui.catalogo != null && viewModel.podeEditar) {
                Surface(color = MaterialTheme.colorScheme.surface, shadowElevation = 8.dp) {
                    Button(onClick = viewModel::salvar, enabled = !ui.ocupado, modifier = Modifier.fillMaxWidth().padding(12.dp).heightIn(min = 48.dp)) {
                        Text(if (ui.ocupado) "Aguarde..." else if (ui.alterado) "Salvar checklist" else "Salvo")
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
            item {
                Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    if (ui.ocupado) LinearProgressIndicator(Modifier.fillMaxWidth())
                    Aviso(ui.erro, ui.mensagem)
                    if (ui.catalogo == null && !ui.ocupado) OutlinedButton(onClick = viewModel::carregar) { Text("Tentar novamente") }
                }
            }
            val catalogo = ui.catalogo ?: return@LazyColumn
            item {
                Cartao {
                    val os = ui.os ?: OsCompleta()
                    Text(listOf(os.veicMarca, os.veicModelo, os.veicPlaca).filter(String::isNotBlank).joinToString(" "), style = MaterialTheme.typography.titleMedium)
                    Text(os.clienteNome)
                    val marcados = dados.itens.values
                    Text("${marcados.count { it.estado == "C" }} conformes · ${marcados.count { it.estado == "A" }} atenção · ${marcados.count { it.estado == "R" }} reparo")
                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        OutlinedButton(onClick = { viewModel.gerar("checklist") }, enabled = !ui.ocupado) { Text("Imprimir checklist") }
                        if (viewModel.veValores) Button(onClick = { viewModel.gerar("relatorio") }, enabled = !ui.ocupado) { Text("Relatório do cliente") }
                    }
                }
            }
            item {
                Cartao("Recepção e identificação") {
                    val id = dados.identificacao
                    fun mudarId(novo: Identificacao) = viewModel.mudar { it.copy(identificacao = novo) }
                    Campo("Técnico", dados.tecnico, { v -> viewModel.mudar { it.copy(tecnico = v) } }, habilitado = edita, max = 120)
                    Campo("Ano/modelo", id.anoModelo, { mudarId(id.copy(anoModelo = it)) }, habilitado = edita, max = 40)
                    Campo("Motor", id.motor, { mudarId(id.copy(motor = it)) }, habilitado = edita, max = 60)
                    Campo("Combustível", id.combustivel, { mudarId(id.copy(combustivel = it)) }, habilitado = edita, max = 40)
                    Campo("Câmbio", id.cambio, { mudarId(id.copy(cambio = it)) }, habilitado = edita, max = 60)
                    Campo("Nível de combustível", id.nivelCombustivel, { mudarId(id.copy(nivelCombustivel = it)) }, habilitado = edita, max = 40)
                    Campo("Data / hora de entrada", id.entrada, { mudarId(id.copy(entrada = it)) }, habilitado = edita, max = 40)
                    Campo("Queixa do cliente", id.queixa, { mudarId(id.copy(queixa = it)) }, habilitado = edita, linhas = 3, max = 2000)
                }
            }
            catalogo.secoes.forEach { secao ->
                val itens = secao.grupos.flatMap { it.itens }
                val expandida = aberta == secao.codigo
                item(key = "s" + secao.codigo) {
                    Surface(color = MaterialTheme.colorScheme.inverseSurface, shape = MaterialTheme.shapes.medium,
                        modifier = Modifier.clickable { aberta = if (expandida) "" else secao.codigo }) {
                        Row(Modifier.fillMaxWidth().padding(14.dp), verticalAlignment = Alignment.CenterVertically) {
                            Text("${secao.codigo} · ${secao.titulo}", Modifier.weight(1f), color = MaterialTheme.colorScheme.inverseOnSurface, fontWeight = FontWeight.Bold)
                            Text("${itens.count { dados.itens[it.n.toString()]?.estado?.isNotBlank() == true }}/${itens.size}  ${if (expandida) "▲" else "▼"}",
                                color = MaterialTheme.colorScheme.inverseOnSurface)
                        }
                    }
                }
                if (expandida) {
                    if (viewModel.podeEditar) item(key = "t" + secao.codigo) {
                        OutlinedButton(enabled = edita, onClick = {
                            viewModel.mudar { d ->
                                val novos = d.itens.toMutableMap()
                                itens.forEach { i ->
                                    val atual = novos[i.n.toString()] ?: ItemChk()
                                    if (atual.estado.isBlank()) novos[i.n.toString()] = atual.copy(estado = "C")
                                }
                                d.copy(itens = novos)
                            }
                        }) { Text("Marcar restantes como conforme") }
                    }
                    items(itens, key = { "i" + it.n }) { item ->
                        val chave = item.n.toString()
                        LinhaItem("${item.n}. ${item.nome}", dados.itens[chave] ?: ItemChk(), edita,
                            onChange = { novo -> viewModel.mudar { it.copy(itens = it.itens + (chave to novo)) } },
                            onOrcar = if (viewModel.podeOrcar) ({ orcar = item.nome }) else null)
                    }
                }
            }
            item {
                Cartao("Itens extras") {
                    dados.extras.forEachIndexed { n, extra ->
                        fun trocar(novo: ExtraChk) = viewModel.mudar { it.copy(extras = it.extras.trocar(n, novo)) }
                        Campo("Nome do item", extra.nome, { trocar(extra.copy(nome = it)) }, habilitado = edita)
                        LinhaItem(extra.nome.ifBlank { "Item extra" }, ItemChk(extra.estado, extra.obs, extra.local), edita,
                            onChange = { trocar(extra.copy(estado = it.estado, obs = it.obs, local = it.local)) },
                            onOrcar = if (viewModel.podeOrcar) ({ orcar = extra.nome }) else null)
                    }
                    if (viewModel.podeEditar) OutlinedButton(enabled = edita && dados.extras.size < 50,
                        onClick = { viewModel.mudar { it.copy(extras = it.extras + ExtraChk()) } }) { Text("Adicionar item") }
                }
            }
            listOf("entrada" to "Fotos: como o veículo chegou", "problema" to "Fotos: problemas encontrados").forEach { (tipo, titulo) ->
                item(key = "f$tipo") {
                    Cartao(titulo) {
                        dados.fotos.forEachIndexed { n, foto ->
                            if (foto.tipo == tipo) {
                                Row(horizontalArrangement = Arrangement.spacedBy(10.dp), verticalAlignment = Alignment.CenterVertically) {
                                    Miniatura(foto.ident, viewModel) { visor = n }
                                    Column(Modifier.weight(1f)) {
                                        Campo("Legenda", foto.legenda, { v -> viewModel.mudar { it.copy(fotos = it.fotos.trocar(n, foto.copy(legenda = v))) } }, habilitado = edita)
                                        if (viewModel.podeEditar) TextButton(enabled = edita,
                                            onClick = { viewModel.mudar { d -> d.copy(fotos = d.fotos.filterIndexed { i, _ -> i != n }) } }) { Text("Retirar do checklist") }
                                    }
                                }
                            }
                        }
                        if (viewModel.podeEditar) Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                            Button(enabled = edita, onClick = { tipoFoto = tipo; camera.launch(viewModel.prepararCaptura()) }) { Text("Câmera") }
                            OutlinedButton(enabled = edita, onClick = { tipoFoto = tipo; galeria.launch("image/*") }) { Text("Galeria") }
                        }
                    }
                }
            }
            val soltas = ui.os?.fotos.orEmpty().filter { f -> dados.fotos.none { it.ident == f } }
            if (viewModel.podeEditar && soltas.isNotEmpty()) item {
                Cartao("Fotos já anexadas à OS") {
                    soltas.forEach { ident ->
                        Row(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalAlignment = Alignment.CenterVertically) {
                            Miniatura(ident, viewModel) {}
                            listOf("entrada" to "Entrada", "problema" to "Problema").forEach { (tipo, rotulo) ->
                                OutlinedButton(enabled = edita, onClick = { viewModel.mudar { it.copy(fotos = it.fotos + FotoChk(ident, tipo)) } }) { Text(rotulo) }
                            }
                        }
                    }
                }
            }
            item {
                Cartao("Medições") {
                    MEDICOES.forEach { (chave, nome) ->
                        Text(nome)
                        Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                            RODAS.forEach { roda ->
                                val k = "${chave}_$roda"
                                Campo(roda, dados.medicoes[k].orEmpty(), { v -> viewModel.mudar { it.copy(medicoes = it.medicoes + (k to v)) } },
                                    modifier = Modifier.weight(1f), habilitado = edita, teclado = KeyboardType.Decimal, max = 20)
                            }
                        }
                    }
                    listOf("tensao_repouso" to "Bateria em repouso (V)", "tensao_partida" to "Na partida (V)",
                        "tensao_carga" to "Carga (V)", "historico_oleo" to "Histórico óleo / distribuição").forEach { (k, nome) ->
                        Campo(nome, dados.medicoes[k].orEmpty(), { v -> viewModel.mudar { it.copy(medicoes = it.medicoes + (k to v)) } }, habilitado = edita, max = 100)
                    }
                }
            }
            item {
                Cartao("Códigos de falha (DTC)") {
                    dados.dtcs.forEachIndexed { n, dtc ->
                        fun trocar(novo: Dtc) = viewModel.mudar { it.copy(dtcs = it.dtcs.trocar(n, novo)) }
                        Campo("Código", dtc.codigo, { trocar(dtc.copy(codigo = it)) }, habilitado = edita, max = 30)
                        Campo("Módulo / status", dtc.modulo, { trocar(dtc.copy(modulo = it)) }, habilitado = edita, max = 100)
                        Campo("Descrição / evidência", dtc.descricao, { trocar(dtc.copy(descricao = it)) }, habilitado = edita, max = 300)
                        Campo("Ação recomendada", dtc.acao, { trocar(dtc.copy(acao = it)) }, habilitado = edita, max = 300)
                        HorizontalDivider()
                    }
                    if (viewModel.podeEditar) OutlinedButton(enabled = edita && dados.dtcs.size < 30,
                        onClick = { viewModel.mudar { it.copy(dtcs = it.dtcs + Dtc()) } }) { Text("Adicionar código") }
                }
            }
            item {
                Cartao("Teste de rodagem") {
                    val r = dados.rodagem
                    fun trocar(novo: Rodagem) = viewModel.mudar { it.copy(rodagem = novo) }
                    Opcoes(listOf("s" to "Realizado", "n" to "Não realizado"),
                        when (r.realizado) { true -> "s"; false -> "n"; null -> "" }, edita) { trocar(r.copy(realizado = it == "s")) }
                    Campo("Motivo", r.motivo, { trocar(r.copy(motivo = it)) }, habilitado = edita, max = 300)
                    Campo("Km inicial", r.kmInicial, { trocar(r.copy(kmInicial = it)) }, habilitado = edita, teclado = KeyboardType.Number, max = 20)
                    Campo("Km final", r.kmFinal, { trocar(r.copy(kmFinal = it)) }, habilitado = edita, teclado = KeyboardType.Number, max = 20)
                    Campo("Responsável", r.responsavel, { trocar(r.copy(responsavel = it)) }, habilitado = edita, max = 120)
                }
            }
            item {
                Cartao("Plano de intervenção e conclusão") {
                    dados.plano.forEachIndexed { n, p ->
                        fun trocar(novo: Plano) = viewModel.mudar { it.copy(plano = it.plano.trocar(n, novo)) }
                        Campo("Item", p.item, { trocar(p.copy(item = it)) }, habilitado = edita)
                        Campo("Serviço recomendado", p.servico, { trocar(p.copy(servico = it)) }, habilitado = edita, max = 300)
                        Opcoes(listOf("A" to "Atenção", "R" to "Reparo"), p.prioridade, edita) { trocar(p.copy(prioridade = it)) }
                        Campo("Prazo / km", p.prazo, { trocar(p.copy(prazo = it)) }, habilitado = edita)
                        HorizontalDivider()
                    }
                    if (viewModel.podeEditar) OutlinedButton(enabled = edita, onClick = {
                        viewModel.mudar { d ->
                            val ja = d.plano.map { it.item }.toSet()
                            val nomes = catalogo.secoes.flatMap { s -> s.grupos.flatMap { it.itens } }.associate { it.n.toString() to it.nome }
                            val achados = d.itens.entries.map { (k, v) -> Triple(nomes[k].orEmpty(), v.estado, v.obs) } +
                                d.extras.map { Triple(it.nome, it.estado, it.obs) }
                            val novos = achados.filter { (nome, estado, _) -> (estado == "A" || estado == "R") && nome !in ja }
                                .map { (nome, estado, obs) -> Plano(item = nome, servico = obs.take(300), prioridade = estado) }
                            d.copy(plano = (d.plano + novos).take(100))
                        }
                    }) { Text("Preencher com itens A e R") }
                    Text("Conclusão")
                    Opcoes(catalogo.conclusoes.map { it.key to it.value }, dados.conclusao, edita) { v -> viewModel.mudar { it.copy(conclusao = v) } }
                    Text("Situação")
                    Opcoes(listOf("RASCUNHO" to "Rascunho", "CONCLUIDO" to "Concluído"), dados.status, edita) { v -> viewModel.mudar { it.copy(status = v) } }
                    Campo("Observações complementares", dados.observacoes, { v -> viewModel.mudar { it.copy(observacoes = v) } }, habilitado = edita, linhas = 3, max = 5000)
                    Campo("Restrições / não verificados", dados.restricoes, { v -> viewModel.mudar { it.copy(restricoes = v) } }, habilitado = edita, linhas = 3, max = 5000)
                    Campo("Medições adicionais", dados.medicoesAdicionais, { v -> viewModel.mudar { it.copy(medicoesAdicionais = v) } }, habilitado = edita, linhas = 2, max = 5000)
                }
            }
        }
    }
}

@Composable
private fun LinhaItem(titulo: String, item: ItemChk, habilitado: Boolean, onChange: (ItemChk) -> Unit, onOrcar: (() -> Unit)?) {
    val c = MaterialTheme.colorScheme
    val alerta = item.estado == "A" || item.estado == "R"
    Cartao {
        Text(titulo, style = MaterialTheme.typography.bodyLarge)
        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(6.dp)) {
            ESTADOS.forEach { estado ->
                val marcado = item.estado == estado
                Box(
                    Modifier.weight(1f).height(44.dp).clip(MaterialTheme.shapes.small)
                        .background(if (marcado) COR_ESTADO.getValue(estado) else c.surfaceVariant)
                        .clickable(enabled = habilitado) { onChange(item.copy(estado = if (marcado) "" else estado)) },
                    contentAlignment = Alignment.Center,
                ) { Text(estado, color = if (marcado) Color.White else c.onSurfaceVariant, fontWeight = FontWeight.Bold) }
            }
        }
        if (alerta || item.obs.isNotBlank() || item.local.isNotBlank()) {
            Campo("Observação", item.obs, { onChange(item.copy(obs = it)) }, habilitado = habilitado, max = 500)
            Campo("Local (DE, DD, TE, TD)", item.local, { onChange(item.copy(local = it)) }, habilitado = habilitado, max = 60)
            if (alerta && onOrcar != null) TextButton(onClick = onOrcar, enabled = habilitado) { Text("Adicionar ao orçamento") }
        }
    }
}

@Composable
private fun Miniatura(ident: String, viewModel: ChecklistViewModel, onClick: () -> Unit) {
    val item = remember(ident) { PhotoItem.Remote(ident) }
    val bitmap by rememberPhotoBitmap(item, viewModel.photoLoader, maxSide = 384)
    Box(
        Modifier.size(84.dp).clip(MaterialTheme.shapes.medium).background(MaterialTheme.colorScheme.surfaceVariant).clickable(onClick = onClick),
        contentAlignment = Alignment.Center,
    ) {
        val imagem = bitmap
        if (imagem != null) Image(imagem.asImageBitmap(), "Foto da inspeção", Modifier.fillMaxSize(), contentScale = ContentScale.Crop)
        else Text("Foto", style = MaterialTheme.typography.labelSmall)
    }
}

@Composable
private fun DialogoOrcamento(nome: String, onFechar: () -> Unit, onIncluir: (String, Boolean, Double, Double) -> Unit) {
    var descricao by remember { mutableStateOf(nome) }
    var tipo by remember { mutableStateOf("servico") }
    var qtd by remember { mutableStateOf("1") }
    var valor by remember { mutableStateOf("") }
    val q = Formatos.numero(qtd)
    val v = Formatos.numero(valor)
    AlertDialog(
        onDismissRequest = onFechar,
        title = { Text("Adicionar ao orçamento") },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                Opcoes(listOf("servico" to "Serviço", "peca" to "Peça"), tipo) { tipo = it }
                Campo("Descrição", descricao, { descricao = it })
                Campo("Quantidade", qtd, { qtd = it }, teclado = KeyboardType.Decimal, max = 8)
                Campo("Valor unitário (R$)", valor, { valor = it }, teclado = KeyboardType.Decimal, max = 12)
            }
        },
        confirmButton = {
            TextButton(
                enabled = descricao.isNotBlank() && q != null && q > 0 && v != null && v >= 0,
                onClick = { onIncluir(descricao.trim(), tipo == "peca", q!!, v!!) },
            ) { Text("Incluir") }
        },
        dismissButton = { TextButton(onClick = onFechar) { Text("Cancelar") } },
    )
}
