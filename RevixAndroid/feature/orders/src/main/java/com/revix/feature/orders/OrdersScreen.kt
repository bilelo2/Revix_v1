package com.revix.feature.orders

import androidx.compose.foundation.background
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Add
import androidx.compose.material.icons.filled.Build
import androidx.compose.material.icons.filled.Email
import androidx.compose.material.icons.filled.ShoppingCart
import androidx.compose.material.icons.filled.ExitToApp
import androidx.compose.material.icons.filled.List
import androidx.compose.material.icons.filled.Refresh
import androidx.compose.material.icons.filled.Search
import androidx.compose.material3.*
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.hilt.navigation.compose.hiltViewModel
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.revix.core.common.StatusPalette
import com.revix.core.database.OrderEntity
import androidx.compose.foundation.Image
import androidx.compose.ui.draw.clip
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.painterResource
import androidx.compose.runtime.remember

private val STATUS_OPTIONS = listOf("" to "Todas", "ORÇAMENTO" to "Orçamento", "APROVADO" to "Aprovado",
    "EM EXECUÇÃO" to "Em execução", "AGUARDANDO PEÇA" to "Aguardando peça", "PRONTO" to "Pronto",
    "FINALIZADA" to "Finalizada")

@Composable
fun OrdersScreen(
    onOpenOrder: (String) -> Unit,
    onLogout: () -> Unit,
    gestao: Boolean = false,
    onNovaOs: (() -> Unit)? = null,
    onFinanceiro: (() -> Unit)? = null,
    onEstoque: (() -> Unit)? = null,
    onSuporte: (() -> Unit)? = null,
    faixa: @Composable () -> Unit = {},
    sino: @Composable () -> Unit = {},
    codigoOficina: String = "",
    viewModel: OrdersViewModel = hiltViewModel(),
) {
    val state by viewModel.ui.collectAsStateWithLifecycle()
    val orders by viewModel.orders.collectAsStateWithLifecycle()
    val c = MaterialTheme.colorScheme
    // Ao voltar de criar/editar uma OS a lista precisa refletir o servidor.
    LaunchedEffect(Unit) { viewModel.refresh() }

    Scaffold(
        containerColor = c.background,
        contentWindowInsets = WindowInsets(0, 0, 0, 0),
        bottomBar = {
            Surface(color = c.inverseSurface) {
                Row(Modifier.fillMaxWidth().padding(horizontal = 4.dp, vertical = 6.dp),
                    horizontalArrangement = Arrangement.SpaceEvenly, verticalAlignment = Alignment.CenterVertically) {
                    // Ícone sobre o texto e largura repartida: com 4 botões (administrador) o "Sair" não sai da tela.
                    val cor = c.inverseOnSurface
                    @Composable
                    fun Item(rotulo: String, icone: androidx.compose.ui.graphics.vector.ImageVector, acao: () -> Unit) {
                        TextButton(onClick = acao, modifier = Modifier.weight(1f), contentPadding = PaddingValues(horizontal = 2.dp, vertical = 4.dp)) {
                            Column(horizontalAlignment = Alignment.CenterHorizontally) {
                                Icon(icone, null, tint = cor)
                                Text(rotulo, color = cor, style = MaterialTheme.typography.labelMedium, maxLines = 1)
                            }
                        }
                    }
                    onNovaOs?.let { Item("Nova OS", Icons.Default.Add, it) }
                    onEstoque?.let { Item("Estoque", Icons.Default.Build, it) }
                    onFinanceiro?.let { Item("Financeiro", Icons.Default.ShoppingCart, it) }
                    onSuporte?.let { Item("Suporte", Icons.Default.Email, it) }
                    Item("Sair", Icons.Default.ExitToApp, onLogout)
                }
            }
        },
    ) { padding ->
        LazyColumn(
            modifier = Modifier.fillMaxSize().padding(padding),
            contentPadding = PaddingValues(bottom = 20.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp),
        ) {
            item {
                Column(Modifier.fillMaxWidth().background(c.inverseSurface).padding(20.dp),
                    verticalArrangement = Arrangement.spacedBy(12.dp)) {
                    Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                        BrandIcon(Modifier.size(40.dp).clip(MaterialTheme.shapes.small))
                        Spacer(Modifier.width(12.dp))
                        Column(Modifier.weight(1f)) {
                            Text("Revix", style = MaterialTheme.typography.headlineMedium, color = c.inverseOnSurface)
                            Text("PAINEL OPERACIONAL", style = MaterialTheme.typography.labelMedium, color = c.inversePrimary)
                            if (codigoOficina.isNotBlank()) Text("Código da oficina: $codigoOficina", style = MaterialTheme.typography.labelMedium, color = Color(0xFFAAB9D0))
                        }
                        sino()
                        IconButton(onClick = viewModel::refresh, enabled = !state.loading) {
                            Icon(Icons.Default.Refresh, "Atualizar serviços", tint = c.inverseOnSurface)
                        }
                    }
                    faixa()
                    Text("Ordens de serviço", style = MaterialTheme.typography.headlineSmall, color = c.inverseOnSurface)
                    Text("Acompanhe suas ordens de serviço.", color = Color(0xFFAAB9D0), style = MaterialTheme.typography.bodyMedium)
                    if (state.query.isBlank() && state.status.isBlank()) {
                        Text("Ordens carregadas", color = Color(0xFFAAB9D0), style = MaterialTheme.typography.labelMedium)
                        Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                            Metric("Em execução", orders.count { it.status == "EM EXECUÇÃO" }, Modifier.weight(1f))
                            Metric("Aguardando peça", orders.count { it.status == "AGUARDANDO PEÇA" }, Modifier.weight(1f))
                        }
                    }
                }
            }
            item {
                Column(Modifier.padding(horizontal = 16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    OutlinedTextField(
                        value = state.query, onValueChange = viewModel::onQuery,
                        placeholder = { Text("Buscar OS, cliente, placa ou defeito") },
                        leadingIcon = { Icon(Icons.Default.Search, null) },
                        singleLine = true, modifier = Modifier.fillMaxWidth(),
                        shape = MaterialTheme.shapes.medium,
                        colors = OutlinedTextFieldDefaults.colors(focusedContainerColor = c.surface, unfocusedContainerColor = c.surface),
                    )
                    Row(Modifier.fillMaxWidth().horizontalScroll(rememberScrollState()),
                        horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        STATUS_OPTIONS.forEach { (option, label) ->
                            FilterChip(selected = state.status == option,
                                onClick = { viewModel.onStatus(option) }, label = { Text(label, maxLines = 1) },
                                colors = FilterChipDefaults.filterChipColors(
                                    selectedContainerColor = c.primary, selectedLabelColor = c.onPrimary,
                                    containerColor = c.surface))
                        }
                    }
                    if (state.loading) LinearProgressIndicator(Modifier.fillMaxWidth())
                    state.error?.let { error ->
                        Surface(color = c.errorContainer, shape = MaterialTheme.shapes.medium) {
                            Column(Modifier.fillMaxWidth().padding(12.dp)) {
                                Text(error, color = c.onErrorContainer)
                                TextButton(onClick = viewModel::refresh) { Text("Tentar novamente", color = c.onErrorContainer) }
                            }
                        }
                    }
                    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween,
                        verticalAlignment = Alignment.CenterVertically) {
                        Text("Todas as ordens", style = MaterialTheme.typography.titleMedium)
                        Text(if (state.error != null) "${orders.size} no aparelho" else "${orders.size} de ${state.total}",
                            color = c.onSurfaceVariant, style = MaterialTheme.typography.labelMedium)
                    }
                }
            }
            if (orders.isEmpty() && !state.loading && state.error == null) {
                item {
                    Text("Nenhuma ordem encontrada.", Modifier.padding(20.dp), color = c.onSurfaceVariant)
                }
            }
            items(orders, key = { it.tenantId + ":" + it.numero }) { order ->
                OrderRow(order = order, onClick = { onOpenOrder(order.numero) }, modifier = Modifier.padding(horizontal = 16.dp))
            }
            if (state.loaded < state.total) {
                item {
                    OutlinedButton(onClick = viewModel::loadMore, enabled = !state.loading,
                        modifier = Modifier.fillMaxWidth().padding(horizontal = 16.dp)) { Text("Carregar mais", color = c.onSurface) }
                }
            }
        }
    }
}

@Composable
private fun Metric(label: String, count: Int, modifier: Modifier = Modifier) {
    val c = MaterialTheme.colorScheme
    Surface(modifier, color = c.secondary, shape = MaterialTheme.shapes.medium) {
        Column(Modifier.padding(12.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
            Text(count.toString().padStart(2, '0'), style = MaterialTheme.typography.headlineSmall, color = c.inversePrimary)
            Text(label, color = c.onSecondary, style = MaterialTheme.typography.bodySmall)
        }
    }
}

@Composable
private fun OrderRow(order: OrderEntity, onClick: () -> Unit, modifier: Modifier = Modifier) {
    val c = MaterialTheme.colorScheme
    val badge = StatusPalette.of(order.status)
    Card(modifier = modifier.fillMaxWidth(), shape = MaterialTheme.shapes.large,
        colors = CardDefaults.cardColors(containerColor = c.surface),
        elevation = CardDefaults.cardElevation(defaultElevation = 2.dp)) {
        Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
            Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                Text("OS #${order.numero}", Modifier.weight(1f), style = MaterialTheme.typography.titleMedium)
                Surface(color = Color(badge.background), shape = MaterialTheme.shapes.small) {
                    Text(order.status.ifBlank { "SEM STATUS" }, Modifier.padding(horizontal = 10.dp, vertical = 6.dp),
                        color = Color(badge.content), fontWeight = FontWeight.ExtraBold,
                        style = MaterialTheme.typography.labelMedium)
                }
            }
            Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                Surface(color = c.secondaryContainer, shape = MaterialTheme.shapes.medium) {
                    Icon(Icons.Default.Build, null, Modifier.padding(14.dp).size(26.dp), tint = c.onSecondaryContainer)
                }
                Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                    Text(listOf(order.veicMarca, order.veicModelo).filter { it.isNotBlank() }.joinToString(" ").ifBlank { "Veículo não informado" },
                        style = MaterialTheme.typography.titleMedium)
                    Text(order.veicPlaca.ifBlank { "Placa não informada" }, color = c.onSurfaceVariant, fontWeight = FontWeight.SemiBold)
                    Text(order.clienteNome.ifBlank { "Cliente não informado" }, color = c.onSurfaceVariant,
                        maxLines = 2, overflow = TextOverflow.Ellipsis)
                }
            }
            HorizontalDivider(color = c.outlineVariant)
            if (order.defeito.isNotBlank()) Text("Defeito: ${order.defeito}", style = MaterialTheme.typography.bodyMedium)
            Button(onClick = onClick, modifier = Modifier.fillMaxWidth().heightIn(min = 48.dp),
                shape = MaterialTheme.shapes.medium,
                colors = ButtonDefaults.buttonColors(containerColor = c.inverseSurface, contentColor = c.inverseOnSurface)) {
                Text("Acessar serviço")
            }
        }
    }
}

@Composable
private fun BrandIcon(modifier: Modifier) {
    val context = LocalContext.current
    val id = remember { context.resources.getIdentifier("ic_rx", "drawable", context.packageName) }
    if (id != 0) Image(painterResource(id), null, modifier)
}
