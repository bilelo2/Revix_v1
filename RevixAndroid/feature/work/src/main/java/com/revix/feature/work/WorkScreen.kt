package com.revix.feature.work

import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material3.Button
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import androidx.hilt.navigation.compose.hiltViewModel
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.revix.core.database.PendingOperationEntity

@Composable
fun WorkScreen(
    onBack: () -> Unit,
    viewModel: WorkViewModel = hiltViewModel(),
) {
    val order by viewModel.order.collectAsStateWithLifecycle()
    val photos by viewModel.photos.collectAsStateWithLifecycle()
    val operations by viewModel.operations.collectAsStateWithLifecycle()
    val state by viewModel.ui.collectAsStateWithLifecycle()

    LaunchedEffect(order?.numero, order?.versao) { viewModel.seedFrom(order) }

    val cameraLauncher = rememberLauncherForActivityResult(ActivityResultContracts.TakePicture()) { ok ->
        viewModel.onCaptureResult(ok)
    }
    val galleryLauncher = rememberLauncherForActivityResult(ActivityResultContracts.GetContent()) { uri ->
        if (uri != null) viewModel.onGalleryPhoto(uri)
    }

    val conflicts = operations.filter { it.status == PendingOperationEntity.STATUS_CONFLITO }
    val pendingCount = operations.count {
        it.status in setOf(
            PendingOperationEntity.STATUS_PENDENTE,
            PendingOperationEntity.STATUS_PROCESSANDO,
        )
    }

    Column(Modifier.fillMaxSize().padding(16.dp)) {
        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
            Text("OS ${viewModel.numero}", style = MaterialTheme.typography.headlineSmall)
            TextButton(onClick = onBack) { Text("Voltar") }
        }
        order?.let { current ->
            Text("Cliente: ${current.clienteNome.ifBlank { "—" }}")
            Text(listOf(current.veicMarca, current.veicModelo, current.veicPlaca, current.veicCor)
                .filter { it.isNotBlank() }.joinToString(" · "))
            Text("Defeito: ${current.defeito.ifBlank { "—" }}")
            Text("Versão: ${current.versao} · Status: ${current.status}")
        }

        OutlinedTextField(
            value = state.diagnostico,
            onValueChange = viewModel::onDiagnostico,
            label = { Text("Diagnóstico") },
            minLines = 4,
            modifier = Modifier.fillMaxWidth().padding(top = 12.dp),
        )
        Text("Status técnico", modifier = Modifier.padding(top = 12.dp))
        Row(Modifier.fillMaxWidth()) {
            WorkViewModel.TECHNICAL_STATUSES.forEach { option ->
                OutlinedButton(
                    onClick = { viewModel.onStatus(option) },
                    enabled = !state.loading,
                    modifier = Modifier.padding(end = 4.dp),
                ) { Text(option) }
            }
        }
        Button(
            onClick = viewModel::saveWork,
            enabled = !state.loading,
            modifier = Modifier.fillMaxWidth().padding(top = 12.dp),
        ) { Text(if (state.loading) "Enviando..." else "Registrar diagnóstico") }

        Row(Modifier.fillMaxWidth().padding(top = 12.dp)) {
            Button(
                onClick = { cameraLauncher.launch(viewModel.prepareCapture()) },
                modifier = Modifier.padding(end = 8.dp),
            ) { Text("Câmera") }
            OutlinedButton(onClick = { galleryLauncher.launch("image/*") }) { Text("Galeria") }
        }

        Text("Fotos na fila: ${photos.count { !it.sent }}  |  pendências: $pendingCount")

        if (conflicts.isNotEmpty()) {
            Text(
                "Conflito: ${conflicts.last().lastError ?: "A OS foi alterada por outro usuário."}",
                color = MaterialTheme.colorScheme.error,
                modifier = Modifier.padding(top = 8.dp),
            )
            Button(
                onClick = viewModel::retryConflicts,
                enabled = !state.loading,
                modifier = Modifier.fillMaxWidth(),
            ) { Text("Reenviar diagnóstico (fotos em conflito serão descartadas)") }
            OutlinedButton(
                onClick = viewModel::discardConflicts,
                enabled = !state.loading,
                modifier = Modifier.fillMaxWidth(),
            ) { Text("Descartar operações em conflito") }
        }
        state.error?.let { Text(it, color = MaterialTheme.colorScheme.error) }
        state.message?.let { Text(it, color = MaterialTheme.colorScheme.primary) }

        LazyColumn(Modifier.fillMaxSize().padding(top = 8.dp)) {
            items(photos, key = { it.id }) { photo ->
                Text("${photo.name}${if (photo.sent) " · enviada" else " · aguardando"}")
            }
        }
    }
}
