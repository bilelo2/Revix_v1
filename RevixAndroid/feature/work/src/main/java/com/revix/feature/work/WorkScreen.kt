package com.revix.feature.work

import android.graphics.BitmapFactory
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.ArrowBack
import androidx.compose.material.icons.filled.Build
import androidx.compose.material.icons.filled.Check
import androidx.compose.material.icons.filled.Refresh
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.ImageBitmap
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.unit.dp
import androidx.hilt.navigation.compose.hiltViewModel
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.revix.core.database.LocalPhotoEntity
import com.revix.core.database.PendingOperationEntity
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import java.io.File

private fun statusLabel(value: String) = when (value) {
    "EM EXECUÇÃO" -> "Em execução"
    "AGUARDANDO PEÇA" -> "Aguardando peça"
    "PRONTO" -> "Pronto"
    else -> value
}

@Composable
fun WorkScreen(
    onBack: () -> Unit,
    viewModel: WorkViewModel = hiltViewModel(),
) {
    val order by viewModel.order.collectAsStateWithLifecycle()
    val photos by viewModel.photos.collectAsStateWithLifecycle()
    val operations by viewModel.operations.collectAsStateWithLifecycle()
    val state by viewModel.ui.collectAsStateWithLifecycle()
    val c = MaterialTheme.colorScheme
    LaunchedEffect(order?.numero, order?.versao) { viewModel.seedFrom(order) }

    val cameraLauncher = rememberLauncherForActivityResult(ActivityResultContracts.TakePicture()) { ok ->
        viewModel.onCaptureResult(ok)
    }
    val galleryLauncher = rememberLauncherForActivityResult(ActivityResultContracts.GetContent()) { uri ->
        if (uri != null) viewModel.onGalleryPhoto(uri)
    }
    var launchError by remember { mutableStateOf<String?>(null) }
    val conflicts = operations.filter { it.status == PendingOperationEntity.STATUS_CONFLITO }
    val failed = operations.filter { it.status == PendingOperationEntity.STATUS_ERRO }
    val pendingCount = operations.count {
        it.status in setOf(PendingOperationEntity.STATUS_PENDENTE, PendingOperationEntity.STATUS_PROCESSANDO)
    }
    val current = order
    Scaffold(
        containerColor = c.background,
        contentWindowInsets = WindowInsets(0, 0, 0, 0),
        topBar = {
            Surface(color = c.inverseSurface) {
                Column(Modifier.fillMaxWidth()) {
                    Row(Modifier.fillMaxWidth().padding(horizontal = 8.dp, vertical = 8.dp),
                        verticalAlignment = Alignment.CenterVertically) {
                        IconButton(onClick = onBack) { Icon(Icons.Default.ArrowBack, "Voltar", tint = c.inverseOnSurface) }
                        Column(Modifier.weight(1f)) {
                            Image(painterResource(com.revix.core.common.R.drawable.revix_wordmark), contentDescription = "Revix", modifier = Modifier.width(112.dp).height(24.dp))
                            Text("DETALHES DA OS", style = MaterialTheme.typography.labelMedium, color = c.primary)
                        }
                        IconButton(onClick = viewModel::refresh) {
                            Icon(Icons.Default.Refresh, "Atualizar OS", tint = c.inverseOnSurface)
                        }
                    }
                    Box(Modifier.fillMaxWidth().height(3.dp).background(c.primary))
                }
            }
        },
    ) { padding ->
        LazyColumn(
            modifier = Modifier.fillMaxSize().padding(padding),
            contentPadding = PaddingValues(16.dp),
            verticalArrangement = Arrangement.spacedBy(14.dp),
        ) {
            item {
                Surface(color = c.inverseSurface, shape = MaterialTheme.shapes.large) {
                    Column(Modifier.fillMaxWidth().padding(16.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
                        Text("OS #${viewModel.numero}", color = c.inverseOnSurface, style = MaterialTheme.typography.headlineSmall)
                        current?.let {
                            Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                                Surface(color = c.secondary, shape = MaterialTheme.shapes.medium) {
                                    Icon(Icons.Default.Build, null, Modifier.padding(14.dp).size(28.dp), tint = c.primary)
                                }
                                Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                                    Text(listOf(it.veicMarca, it.veicModelo).filter(String::isNotBlank).joinToString(" ").ifBlank { "Veículo" },
                                        color = c.inverseOnSurface, style = MaterialTheme.typography.titleMedium)
                                    Text(it.veicPlaca.ifBlank { "Placa não informada" }, color = c.inverseOnSurface)
                                    Text(it.clienteNome.ifBlank { "Cliente não informado" }, color = c.inverseOnSurface, style = MaterialTheme.typography.bodySmall)
                                }
                            }
                            Text(statusLabel(it.status), color = c.primary, style = MaterialTheme.typography.labelLarge)
                            Text("Defeito: ${it.defeito.ifBlank { "Não informado" }}", color = c.inverseOnSurface)
                            val extra = listOf(it.veicCor, it.veicKm.takeIf(String::isNotBlank)?.let { km -> "$km km" }.orEmpty()).filter(String::isNotBlank)
                            if (extra.isNotEmpty()) Text(extra.joinToString(" · "), color = c.inverseOnSurface, style = MaterialTheme.typography.bodySmall)
                        } ?: Text("Dados da OS ainda não disponíveis.", color = c.inverseOnSurface)
                    }
                }
            }
            item {
                Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    Text("Diagnóstico técnico", style = MaterialTheme.typography.titleLarge)
                    OutlinedTextField(value = state.diagnostico, onValueChange = viewModel::onDiagnostico,
                        placeholder = { Text("Descreva os problemas identificados...") }, minLines = 4,
                        modifier = Modifier.fillMaxWidth(), shape = MaterialTheme.shapes.medium,
                        colors = OutlinedTextFieldDefaults.colors(focusedContainerColor = c.surface, unfocusedContainerColor = c.surface))
                    Text("Status técnico", style = MaterialTheme.typography.titleMedium)
                    Row(Modifier.fillMaxWidth().horizontalScroll(rememberScrollState()),
                        horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        WorkViewModel.TECHNICAL_STATUSES.forEach { option ->
                            FilterChip(selected = state.status == option, onClick = { viewModel.onStatus(option) },
                                enabled = !state.loading, label = { Text(statusLabel(option), maxLines = 1) },
                                colors = FilterChipDefaults.filterChipColors(selectedContainerColor = c.inverseSurface,
                                    selectedLabelColor = c.primary))
                        }
                    }
                    Button(onClick = viewModel::saveWork, enabled = !state.loading && current != null && state.diagnostico.isNotBlank(),
                        modifier = Modifier.fillMaxWidth().heightIn(min = 52.dp), shape = MaterialTheme.shapes.medium) {
                        Text(if (state.loading) "Processando..." else "Registrar diagnóstico")
                    }
                }
            }
            item {
                Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                    Text("Evidências", style = MaterialTheme.typography.titleLarge)
                    Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                        Button(onClick = {
                            launchError = null
                            runCatching { cameraLauncher.launch(viewModel.prepareCapture()) }
                                .onFailure { launchError = "Não foi possível abrir a câmera." }
                        }, modifier = Modifier.weight(1f).heightIn(min = 48.dp), enabled = current != null,
                            shape = MaterialTheme.shapes.medium,
                            colors = ButtonDefaults.buttonColors(containerColor = c.inverseSurface, contentColor = c.inverseOnSurface)) { Text("Câmera") }
                        OutlinedButton(onClick = {
                            launchError = null
                            runCatching { galleryLauncher.launch("image/*") }
                                .onFailure { launchError = "Não foi possível abrir a galeria." }
                        }, enabled = current != null, modifier = Modifier.weight(1f).heightIn(min = 48.dp),
                            shape = MaterialTheme.shapes.medium) { Text("Galeria", color = c.onSurface) }
                    }
                    Surface(color = c.surface, shape = MaterialTheme.shapes.medium) {
                        Column(Modifier.fillMaxWidth().padding(12.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                            Text("${photos.count { it.sent }} foto(s) enviada(s) · ${photos.count { !it.sent }} não enviada(s)")
                            Text("$pendingCount operação(ões) pendente(s)", color = c.onSurfaceVariant, style = MaterialTheme.typography.bodySmall)
                        }
                    }
                }
            }
            if (conflicts.isNotEmpty()) {
                item {
                    Surface(color = c.errorContainer, shape = MaterialTheme.shapes.medium) {
                        Column(Modifier.padding(12.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                            Text("Conflito: ${conflicts.last().lastError ?: "A OS foi alterada por outro usuário."}", color = c.onErrorContainer)
                            Button(onClick = viewModel::retryConflicts, enabled = !state.loading, modifier = Modifier.fillMaxWidth()) {
                                Text("Reenviar diagnóstico (fotos em conflito serão descartadas)")
                            }
                            OutlinedButton(onClick = viewModel::discardConflicts, enabled = !state.loading, modifier = Modifier.fillMaxWidth()) {
                                Text("Descartar operações em conflito", color = c.onErrorContainer)
                            }
                        }
                    }
                }
            }
            if (failed.isNotEmpty() || state.error != null || launchError != null || state.message != null) {
                item {
                    Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                        failed.forEach { Text(it.lastError ?: "Operação não enviada.", color = c.error) }
                        state.error?.let { Text(it, color = c.error) }
                        launchError?.let { Text(it, color = c.error) }
                        state.message?.let { Text(it, color = c.onSurface) }
                    }
                }
            }
            items(photos, key = { it.id }) { photo ->
                val op = operations.find { it.id == photo.operationId }
                val label = when {
                    photo.sent -> "Foto enviada"
                    op?.status == PendingOperationEntity.STATUS_ERRO -> "Falha no envio"
                    op?.status == PendingOperationEntity.STATUS_CONFLITO -> "Conflito"
                    else -> "Aguardando envio"
                }
                PhotoRow(photo, label)
            }
        }
    }
}

@Composable
private fun PhotoRow(photo: LocalPhotoEntity, label: String) {
    val c = MaterialTheme.colorScheme
    val bitmap by produceState<ImageBitmap?>(null, photo.path) {
        value = withContext(Dispatchers.IO) {
            runCatching {
                if (!File(photo.path).isFile) return@runCatching null
                val bounds = BitmapFactory.Options().apply { inJustDecodeBounds = true }
                BitmapFactory.decodeFile(photo.path, bounds)
                var sample = 1
                while (maxOf(bounds.outWidth, bounds.outHeight) / sample > 512) sample *= 2
                BitmapFactory.decodeFile(photo.path, BitmapFactory.Options().apply { inSampleSize = sample })?.asImageBitmap()
            }.getOrNull()
        }
    }
    Surface(color = c.surface, shape = MaterialTheme.shapes.medium) {
        Row(Modifier.fillMaxWidth().padding(10.dp), verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(12.dp)) {
            val image = bitmap
            if (image != null) Image(image, "Evidência fotográfica", Modifier.size(64.dp).clip(MaterialTheme.shapes.small), contentScale = ContentScale.Crop)
            else Box(Modifier.size(64.dp).background(c.surfaceVariant, MaterialTheme.shapes.small), contentAlignment = Alignment.Center) {
                Text("Foto", style = MaterialTheme.typography.labelSmall)
            }
            Column(Modifier.weight(1f)) {
                Text(label, style = MaterialTheme.typography.titleMedium, color = if (photo.sent) c.tertiary else c.onSurface)
                if (image == null) Text("Miniatura indisponível", style = MaterialTheme.typography.bodySmall, color = c.onSurfaceVariant)
            }
            if (photo.sent) Icon(Icons.Default.Check, "Enviada", tint = c.tertiary)
        }
    }
}
