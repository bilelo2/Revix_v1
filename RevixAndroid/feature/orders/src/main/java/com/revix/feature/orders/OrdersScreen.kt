package com.revix.feature.orders

import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import androidx.hilt.navigation.compose.hiltViewModel
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.revix.core.database.OrderEntity

private val STATUS_OPTIONS = listOf("", "EM EXECUÇÃO", "AGUARDANDO PEÇA", "PRONTO")

@Composable
fun OrdersScreen(
    onOpenOrder: (String) -> Unit,
    onLogout: () -> Unit,
    viewModel: OrdersViewModel = hiltViewModel(),
) {
    val state by viewModel.ui.collectAsStateWithLifecycle()
    val orders by viewModel.orders.collectAsStateWithLifecycle()

    Column(Modifier.fillMaxSize().padding(16.dp)) {
        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
            Text("OS atribuídas", style = MaterialTheme.typography.headlineSmall)
            Row {
                TextButton(onClick = viewModel::refresh) { Text("Atualizar") }
                TextButton(onClick = onLogout) { Text("Sair") }
            }
        }
        OutlinedTextField(
            value = state.query,
            onValueChange = viewModel::onQuery,
            label = { Text("Buscar (número, cliente, placa, defeito)") },
            singleLine = true,
            modifier = Modifier.fillMaxWidth(),
        )
        Row(Modifier.fillMaxWidth().padding(top = 8.dp)) {
            STATUS_OPTIONS.forEach { option ->
                OutlinedButton(
                    onClick = { viewModel.onStatus(option) },
                    modifier = Modifier.padding(end = 4.dp),
                ) { Text(if (option.isEmpty()) "Todas" else option) }
            }
        }
        state.error?.let { error ->
            Text(error, color = MaterialTheme.colorScheme.error, modifier = Modifier.padding(top = 8.dp))
        }
        Text("${state.loaded} de ${state.total} OS", modifier = Modifier.padding(top = 8.dp))

        LazyColumn(
            modifier = Modifier.fillMaxSize().padding(top = 8.dp),
            verticalArrangement = Arrangement.spacedBy(8.dp),
        ) {
            items(orders, key = { it.tenantId + ":" + it.numero }) { order ->
                OrderRow(order = order, onClick = { onOpenOrder(order.numero) })
            }
            item {
                if (state.loaded < state.total) {
                    OutlinedButton(
                        onClick = viewModel::loadMore,
                        enabled = !state.loading,
                        modifier = Modifier.fillMaxWidth(),
                    ) { Text(if (state.loading) "Carregando..." else "Carregar mais") }
                }
            }
        }
    }
}

@Composable
private fun OrderRow(order: OrderEntity, onClick: () -> Unit) {
    Card(
        onClick = onClick,
        colors = CardDefaults.cardColors(),
        modifier = Modifier.fillMaxWidth().clickable(onClick = onClick),
    ) {
        Column(Modifier.padding(12.dp)) {
            Text("OS ${order.numero}", style = MaterialTheme.typography.titleMedium)
            Text(order.clienteNome.ifBlank { "Cliente não informado" })
            Text(listOf(order.veicMarca, order.veicModelo, order.veicPlaca)
                .filter { it.isNotBlank() }.joinToString(" · "))
            Text("Status: ${order.status}  |  versão ${order.versao}")
        }
    }
}
