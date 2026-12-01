package com.revix.feature.orders

import androidx.compose.foundation.Image
import androidx.compose.ui.res.painterResource
import androidx.compose.foundation.background
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Build
import androidx.compose.material.icons.filled.ExitToApp
import androidx.compose.material.icons.filled.List
import androidx.compose.material.icons.filled.Refresh
import androidx.compose.material.icons.filled.Search
import androidx.compose.material3.*
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.hilt.navigation.compose.hiltViewModel
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.revix.core.database.OrderEntity

private val STATUS_OPTIONS = listOf("" to "Todas", "ORÇAMENTO" to "Orçamento",
    "APROVADO" to "Aprovado", "EM EXECUÇÃO" to "Em serviço",
    "AGUARDANDO PEÇA" to "Aguardando peças", "PRONTO" to "Pronto", "FINALIZADA" to "Finalizada")

@Composable
fun OrdersScreen(
    onOpenOrder: (String) -> Unit,
    onLogout: () -> Unit,
    viewModel: OrdersViewModel = hiltViewModel(),
    workshopName: String = "",
    userName: String = "",
    role: String = "",
) {
    val state by viewModel.ui.collectAsStateWithLifecycle()
    val orders by viewModel.orders.collectAsStateWithLifecycle()
    val c = MaterialTheme.colorScheme
    val brandRed = Color(0xFFFF4545)
    LaunchedEffect(Unit) { viewModel.refreshSummary() }

    Scaffold(
        containerColor = c.background,
        contentWindowInsets = WindowInsets(0, 0, 0, 0),
        bottomBar = {
            Surface(color = c.inverseSurface) {
                Row(Modifier.fillMaxWidth().padding(horizontal = 24.dp, vertical = 8.dp),
                    horizontalArrangement = Arrangement.SpaceBetween, verticalAlignment = Alignment.CenterVertically) {
                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalAlignment = Alignment.CenterVertically) {
                        Icon(Icons.Default.List, null, tint = brandRed)
                        Text("Serviços", color = brandRed, fontWeight = FontWeight.Bold)
                    }
                    TextButton(onClick = onLogout, colors = ButtonDefaults.textButtonColors(contentColor = c.inverseOnSurface)) {
                        Icon(Icons.Default.ExitToApp, null)
                        Spacer(Modifier.width(8.dp))
                        Text("Sair")
                    }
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
                        Column(Modifier.weight(1f)) {
                            Image(painterResource(com.revix.core.common.R.drawable.revix_wordmark), contentDescription = "Revix", modifier = Modifier.width(164.dp).height(32.dp))
                            Text("PAINEL OPERACIONAL", style = MaterialTheme.typography.labelMedium, color = brandRed)
                        }
                        IconButton(onClick = viewModel::refreshAll, enabled = !state.loading) {
                            Icon(Icons.Default.Refresh, "Atualizar serviços", tint = c.inverseOnSurface)
                        }
                    }
                    if (workshopName.isNotBlank()) Text(workshopName, color = c.inverseOnSurface, style = MaterialTheme.typography.titleMedium)
                    Text(if (userName.isBlank()) "Meus serviços" else "Olá, $userName",
                        style = MaterialTheme.typography.headlineSmall, color = c.inverseOnSurface)
                    Text(if (role == "mecanico") "Suas ordens atribuídas" else "Ordens disponíveis para seu perfil",
                        color = Color(0xFFB7C2D0), style = MaterialTheme.typography.bodyMedium)
                }
            }
            item {
                Column(Modifier.padding(horizontal = 16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    Text("Visão geral", style = MaterialTheme.typography.titleLarge)
                    if (state.summaryLoading) LinearProgressIndicator(Modifier.fillMaxWidth())
                    if (state.summaryError != null) {
                        Text("Resumo indisponível. Atualize para obter os totais do servidor.", color = c.error, style = MaterialTheme.typography.bodySmall)
                        TextButton(onClick = viewModel::refreshSummary) { Text("Atualizar resumo") }
                    }
                    state.summary?.takeIf { state.summaryError == null }?.let { summary ->
                        Card(colors = CardDefaults.cardColors(containerColor = c.surface), shape = MaterialTheme.shapes.large) {
                            Column(Modifier.fillMaxWidth().padding(16.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
                                Text("${summary.total} ordens", style = MaterialTheme.typography.headlineSmall)
                                Text("Distribuição por status", color = c.onSurfaceVariant)
                                STATUS_OPTIONS.drop(1).forEach { (key, label) ->
                                    val count = summary.counts[key] ?: 0
                                    val fraction = if (summary.total > 0) (count.toFloat() / summary.total).coerceIn(0f, 1f) else 0f
                                    val barColor = when (key) {
                                        "EM EXECUÇÃO" -> c.primary
                                        "AGUARDANDO PEÇA" -> Color(0xFFB57A13)
                                        "PRONTO", "FINALIZADA" -> c.tertiary
                                        else -> Color(0xFF63748A)
                                    }
                                    Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
                                        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
                                            Text(label, style = MaterialTheme.typography.bodyMedium)
                                            Text(count.toString(), fontWeight = FontWeight.SemiBold)
                                        }
                                        Box(Modifier.fillMaxWidth().height(8.dp).background(c.surfaceVariant, MaterialTheme.shapes.small)) {
                                            if (fraction > 0f) Box(Modifier.fillMaxWidth(fraction).fillMaxHeight().background(barColor, MaterialTheme.shapes.small))
                                        }
                                    }
                                }
                                val other = summary.counts.filterKeys { key -> STATUS_OPTIONS.none { it.first == key } }.values.sum()
                                if (other > 0) Text("Outros status: $other", color = c.onSurfaceVariant)
                            }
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
                                    selectedContainerColor = c.primary, selectedLabelColor = c.onPrimary))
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
                        Text(if (role == "mecanico") "Ordens atribuídas" else "Ordens de serviço", style = MaterialTheme.typography.titleMedium)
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
            Text(count.toString().padStart(2, '0'), style = MaterialTheme.typography.headlineSmall, color = c.primary)
            Text(label, color = c.onSecondary, style = MaterialTheme.typography.bodySmall)
        }
    }
}

@Composable
private fun OrderRow(order: OrderEntity, onClick: () -> Unit, modifier: Modifier = Modifier) {
    val c = MaterialTheme.colorScheme
    val label = STATUS_OPTIONS.find { it.first == order.status }?.second ?: order.status
    Card(modifier = modifier.fillMaxWidth(), shape = MaterialTheme.shapes.large,
        colors = CardDefaults.cardColors(containerColor = c.surface),
        elevation = CardDefaults.cardElevation(defaultElevation = 2.dp)) {
        Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
            Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                Text("OS #${order.numero}", Modifier.weight(1f), style = MaterialTheme.typography.titleMedium)
                Surface(color = if (order.status == "PRONTO") Color(0xFFD9F2E5) else c.primaryContainer,
                    shape = MaterialTheme.shapes.small) {
                    Text(label.ifBlank { "Sem status" }, Modifier.padding(horizontal = 10.dp, vertical = 6.dp),
                        color = if (order.status == "PRONTO") Color(0xFF17613E) else c.onPrimaryContainer,
                        style = MaterialTheme.typography.labelMedium)
                }
            }
            Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                Surface(color = c.secondaryContainer, shape = MaterialTheme.shapes.medium) {
                    Icon(Icons.Default.Build, null, Modifier.padding(14.dp).size(26.dp), tint = c.secondary)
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
