package com.revix.feature.work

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
import androidx.compose.ui.draw.clip
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.graphics.ImageBitmap
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.unit.dp
import androidx.hilt.navigation.compose.hiltViewModel
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.revix.core.common.StatusPalette
import com.revix.core.database.LocalPhotoEntity
import com.revix.core.database.photoPaths
import androidx.compose.foundation.clickable
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.platform.LocalContext
import com.revix.core.database.PendingOperationEntity

private fun statusLabel(value: String) = when (value) {
    "EM EXECUÇÃO" -> "Em execução"
    "AGUARDANDO PEÇA" -> "Aguardando peça"
    "PRONTO" -> "Pronto"
    else -> value
}

@Composable
fun WorkScreen(
    onBack: () -> Unit,
    onChecklist: () -> Unit,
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
    val remotePhotos = remember(current?.fotos) { current?.photoPaths().orEmpty() }
    val photoItems = remember(remotePhotos, photos) {
        remotePhotos.map<String, PhotoItem> { PhotoItem.Remote(it) } +
            photos.filter { !it.sent }.map { PhotoItem.Local(it.path, it.sent) }
    }
    val somenteConsulta = current?.status == "FINALIZADA"
    var viewerIndex by remember { mutableStateOf<Int?>(null) }
    viewerIndex?.let { index ->
        PhotoViewer(photoItems, index, viewModel.photoLoader, onClose = { viewerIndex = null },
            onRemove = if (somenteConsulta) null else viewModel::removePhoto)
    }
    Scaffold(
        containerColor = c.background,
        contentWindowInsets = WindowInsets(0, 0, 0, 0),
        topBar = {
            Surface(color = c.inverseSurface) {
                Column(Modifier.fillMaxWidth()) {
                    Row(Modifier.fillMaxWidth().padding(horizontal = 8.dp, vertical = 8.dp),
                        verticalAlignment = Alignment.CenterVertically) {
                        IconButton(onClick = onBack) { Icon(Icons.Default.ArrowBack, "Voltar", tint = c.inverseOnSurface) }
                        BrandIcon(Modifier.size(32.dp).clip(MaterialTheme.shapes.small))
                        Spacer(Modifier.width(10.dp))
                        Column(Modifier.weight(1f)) {
                            Text("Revix", style = MaterialTheme.typography.titleLarge, color = c.inverseOnSurface)
                            Text("DETALHES DA OS", style = MaterialTheme.typography.labelMedium, color = c.inversePrimary)
                        }
                        IconButton(onClick = viewModel::refresh) {
                            Icon(Icons.Default.Refresh, "Atualizar OS", tint = c.inverseOnSurface)
                        }
                    }
                    Box(Modifier.fillMaxWidth().height(3.dp).background(c.inversePrimary))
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
                                    Icon(Icons.Default.Build, null, Modifier.padding(14.dp).size(28.dp), tint = c.inversePrimary)
                                }
                                Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                                    Text(listOf(it.veicMarca, it.veicModelo).filter(String::isNotBlank).joinToString(" ").ifBlank { "Veículo" },
                                        color = c.inverseOnSurface, style = MaterialTheme.typography.titleMedium)
                                    Text(it.veicPlaca.ifBlank { "Placa não informada" }, color = c.inverseOnSurface)
                                    Text(it.clienteNome.ifBlank { "Cliente não informado" }, color = c.inverseOnSurface, style = MaterialTheme.typography.bodySmall)
                                }
                            }
                            StatusBadge(it.status)
                            Text("Defeito: ${it.defeito.ifBlank { "Não informado" }}", color = c.inverseOnSurface)
                            val extra = listOf(it.veicCor, it.veicKm.takeIf(String::isNotBlank)?.let { km -> "$km km" }.orEmpty()).filter(String::isNotBlank)
                            if (extra.isNotEmpty()) Text(extra.joinToString(" · "), color = c.inverseOnSurface, style = MaterialTheme.typography.bodySmall)
                        } ?: Text("Dados da OS ainda não disponíveis.", color = c.inverseOnSurface)
                    }
                }
            }
            item {
                Button(onClick = onChecklist, modifier = Modifier.fillMaxWidth().heightIn(min = 52.dp), shape = MaterialTheme.shapes.medium) {
                    Text("Checklist de inspeção")
                }
            }
            item {
                Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    Text("Diagnóstico técnico", style = MaterialTheme.typography.titleLarge)
                    OutlinedTextField(value = state.diagnostico, onValueChange = viewModel::onDiagnostico,
                        placeholder = { Text("Descreva os problemas identificados...") }, minLines = 4,
                        modifier = Modifier.fillMaxWidth(), shape = MaterialTheme.shapes.medium, readOnly = somenteConsulta,
                        colors = OutlinedTextFieldDefaults.colors(focusedContainerColor = c.surface, unfocusedContainerColor = c.surface))
                    Text("Status técnico", style = MaterialTheme.typography.titleMedium)
                    if (somenteConsulta) Text("OS finalizada: somente consulta.")
                    else if (current?.status == "ORÇAMENTO") Text("Em orçamento: o diagnóstico é salvo e o status não muda.")
                    else Row(Modifier.fillMaxWidth().horizontalScroll(rememberScrollState()),
                        horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        WorkViewModel.TECHNICAL_STATUSES.forEach { option ->
                            FilterChip(selected = state.status == option, onClick = { viewModel.onStatus(option) },
                                enabled = !state.loading, label = { Text(statusLabel(option), maxLines = 1) },
                                colors = FilterChipDefaults.filterChipColors(selectedContainerColor = c.inverseSurface,
                                    selectedLabelColor = c.inversePrimary))
                        }
                    }
                    Button(onClick = viewModel::saveWork, enabled = !state.loading && current != null && !somenteConsulta && state.diagnostico.isNotBlank(),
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
                        }, modifier = Modifier.weight(1f).heightIn(min = 48.dp), enabled = current != null && !somenteConsulta,
                            shape = MaterialTheme.shapes.medium,
                            colors = ButtonDefaults.buttonColors(containerColor = c.inverseSurface, contentColor = c.inverseOnSurface)) { Text("Câmera") }
                        OutlinedButton(onClick = {
                            launchError = null
                            runCatching { galleryLauncher.launch("image/*") }
                                .onFailure { launchError = "Não foi possível abrir a galeria." }
                        }, enabled = current != null && !somenteConsulta, modifier = Modifier.weight(1f).heightIn(min = 48.dp),
                            shape = MaterialTheme.shapes.medium) { Text("Galeria", color = c.onSurface) }
                    }
                    Surface(color = c.surface, shape = MaterialTheme.shapes.medium) {
                        Column(Modifier.fillMaxWidth().padding(12.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                            Text("${remotePhotos.size} foto(s) enviada(s) · ${photos.count { !it.sent }} não enviada(s)")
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
            if (photoItems.isNotEmpty()) {
                item {
                    Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                        photoItems.chunked(3).forEachIndexed { row, chunk ->
                            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                                chunk.forEachIndexed { col, item ->
                                    PhotoThumb(item, viewModel.photoLoader, Modifier.weight(1f)) { viewerIndex = row * 3 + col }
                                }
                                repeat(3 - chunk.size) { Spacer(Modifier.weight(1f)) }
                            }
                        }
                    }
                }
            }
        }
    }
}

@Composable
private fun PhotoThumb(item: PhotoItem, loader: PhotoLoader, modifier: Modifier, onClick: () -> Unit) {
    val c = MaterialTheme.colorScheme
    val bitmap by rememberPhotoBitmap(item, loader, maxSide = 384)
    Box(
        modifier.aspectRatio(1f).clip(MaterialTheme.shapes.medium).background(c.surfaceVariant).clickable(onClick = onClick),
        contentAlignment = Alignment.Center,
    ) {
        val image = bitmap
        if (image != null) Image(image.asImageBitmap(), "Abrir foto em tela cheia", Modifier.fillMaxSize(), contentScale = ContentScale.Crop)
        else Text("Foto", style = MaterialTheme.typography.labelSmall, color = c.onSurfaceVariant)
        if (item is PhotoItem.Local) {
            Text(
                "Não enviada", Modifier.align(Alignment.BottomStart).background(Color(0xCC111D32)).padding(horizontal = 6.dp, vertical = 2.dp),
                color = Color.White, style = MaterialTheme.typography.labelSmall,
            )
        }
    }
}

@Composable
private fun StatusBadge(status: String) {
    val colors = StatusPalette.of(status)
    Surface(color = Color(colors.background), shape = MaterialTheme.shapes.small) {
        Text(statusLabel(status).uppercase().ifBlank { "SEM STATUS" }, Modifier.padding(horizontal = 10.dp, vertical = 5.dp),
            color = Color(colors.content), style = MaterialTheme.typography.labelMedium, fontWeight = FontWeight.ExtraBold)
    }
}

@Composable
private fun BrandIcon(modifier: Modifier) {
    val context = LocalContext.current
    val id = remember { context.resources.getIdentifier("ic_rx", "drawable", context.packageName) }
    if (id != 0) Image(painterResource(id), null, modifier)
}
