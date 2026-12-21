package com.revix.feature.work

import android.content.Context
import android.content.Intent
import android.graphics.Bitmap
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.ExperimentalFoundationApi
import androidx.compose.foundation.gestures.awaitEachGesture
import androidx.compose.foundation.gestures.awaitFirstDown
import androidx.compose.foundation.gestures.calculatePan
import androidx.compose.foundation.gestures.calculateZoom
import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.pager.HorizontalPager
import androidx.compose.foundation.pager.rememberPagerState
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Close
import androidx.compose.material.icons.filled.Delete
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.TextButton
import androidx.compose.material.icons.filled.Share
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.produceState
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.input.pointer.positionChanged
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import androidx.compose.ui.window.Dialog
import androidx.compose.ui.window.DialogProperties
import androidx.core.content.FileProvider
import kotlinx.coroutines.launch
import java.io.File

/** Foto exibida na OS: remota (identificador `<tenant>/<arquivo>`) ou local (ainda não sincronizada). */
sealed interface PhotoItem {
    val key: String

    data class Remote(val identifier: String) : PhotoItem {
        override val key get() = "R:$identifier"
    }

    data class Local(val path: String, val sent: Boolean) : PhotoItem {
        override val key get() = "L:$path"
    }
}

@Composable
fun rememberPhotoBitmap(item: PhotoItem, loader: PhotoLoader, maxSide: Int) =
    produceState<Bitmap?>(null, item.key, maxSide) {
        value = when (item) {
            is PhotoItem.Remote -> loader.loadRemote(item.identifier, maxSide)
            is PhotoItem.Local -> loader.loadLocal(item.path, maxSide)
        }
    }

@OptIn(ExperimentalFoundationApi::class)
@Composable
fun PhotoViewer(
    items: List<PhotoItem>,
    startIndex: Int,
    loader: PhotoLoader,
    onClose: () -> Unit,
    onRemove: ((String) -> Unit)? = null,
) {
    if (items.isEmpty()) return
    // A lista pode mudar com o visor aberto (sincronização, atualização da OS):
    // contagem, chave e página precisam ler sempre a versão atual.
    val current by rememberUpdatedState(items)
    val pager = rememberPagerState(initialPage = startIndex.coerceIn(0, items.lastIndex)) { current.size }
    var zoomed by remember { mutableStateOf(false) }
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    var shareError by remember { mutableStateOf(false) }
    var removing by remember { mutableStateOf<String?>(null) }
    removing?.let { identifier ->
        AlertDialog(
            onDismissRequest = { removing = null },
            title = { Text("Remover esta foto?") },
            text = { Text("Ela sai da OS e do checklist.") },
            confirmButton = {
                TextButton(onClick = { removing = null; onClose(); onRemove?.invoke(identifier) }) { Text("Remover") }
            },
            dismissButton = { TextButton(onClick = { removing = null }) { Text("Cancelar") } },
        )
    }

    LaunchedEffect(pager.currentPage) { zoomed = false }

    Dialog(
        onDismissRequest = onClose,
        properties = DialogProperties(usePlatformDefaultWidth = false, decorFitsSystemWindows = false),
    ) {
        Box(Modifier.fillMaxSize().background(Color.Black)) {
            HorizontalPager(
                state = pager,
                modifier = Modifier.fillMaxSize(),
                userScrollEnabled = !zoomed,
                key = { current.getOrNull(it)?.key ?: it },
            ) { page ->
                current.getOrNull(page)?.let { item ->
                    ZoomablePhoto(item, loader, onZoomChanged = { if (pager.currentPage == page) zoomed = it })
                }
            }
            Row(
                Modifier.fillMaxWidth().statusBarsPadding().padding(horizontal = 8.dp, vertical = 4.dp)
                    .background(Color(0x66000000)),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.SpaceBetween,
            ) {
                IconButton(onClick = onClose) { Icon(Icons.Default.Close, "Fechar", tint = Color.White) }
                Text(
                    "${pager.currentPage.coerceAtMost(items.lastIndex) + 1}/${items.size}",
                    color = Color.White,
                    modifier = Modifier.weight(1f).padding(horizontal = 8.dp),
                )
                val shown = current.getOrNull(pager.currentPage)
                if (onRemove != null && shown is PhotoItem.Remote) {
                    IconButton(onClick = { removing = shown.identifier }) {
                        Icon(Icons.Default.Delete, "Remover foto", tint = Color.White)
                    }
                }
                IconButton(onClick = {
                    scope.launch {
                        val item = current.getOrNull(pager.currentPage)
                        shareError = item == null || !sharePhoto(context, item, loader)
                    }
                }) { Icon(Icons.Default.Share, "Compartilhar foto", tint = Color.White) }
            }
            if (shareError) {
                Text(
                    "Não foi possível compartilhar esta foto.",
                    color = Color.White,
                    modifier = Modifier.align(Alignment.BottomCenter).padding(24.dp).background(Color(0x99000000)).padding(8.dp),
                )
            }
        }
    }
}

private suspend fun sharePhoto(context: Context, item: PhotoItem, loader: PhotoLoader): Boolean {
    val file: File = when (item) {
        is PhotoItem.Remote -> loader.remoteFile(item.identifier)
        is PhotoItem.Local -> loader.localFile(item.path)
    } ?: return false
    return runCatching {
        val uri = FileProvider.getUriForFile(context, "${context.packageName}.fileprovider", file)
        val send = Intent(Intent.ACTION_SEND).apply {
            type = "image/jpeg"
            putExtra(Intent.EXTRA_STREAM, uri)
            addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
        }
        context.startActivity(Intent.createChooser(send, "Compartilhar foto").addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
        true
    }.getOrDefault(false)
}

@Composable
private fun ZoomablePhoto(item: PhotoItem, loader: PhotoLoader, onZoomChanged: (Boolean) -> Unit) {
    val bitmap by rememberPhotoBitmap(item, loader, maxSide = 2048)
    var scale by remember { mutableStateOf(1f) }
    var offset by remember { mutableStateOf(Offset.Zero) }
    var failed by remember(item.key) { mutableStateOf(false) }

    LaunchedEffect(bitmap) { if (bitmap == null) { kotlinx.coroutines.delay(8_000); failed = true } else failed = false }

    Box(
        Modifier
            .fillMaxSize()
            .pointerInput(Unit) {
                detectTapGestures(onDoubleTap = {
                    if (scale > 1f) { scale = 1f; offset = Offset.Zero } else scale = 2.5f
                    onZoomChanged(scale > 1f)
                })
            }
            .pointerInput(Unit) {
                awaitEachGesture {
                    awaitFirstDown(requireUnconsumed = false)
                    do {
                        val event = awaitPointerEvent()
                        val zoom = event.calculateZoom()
                        val pan = event.calculatePan()
                        if (scale > 1f || event.changes.size > 1) {
                            val newScale = (scale * zoom).coerceIn(1f, 6f)
                            val maxX = size.width * (newScale - 1f) / 2f
                            val maxY = size.height * (newScale - 1f) / 2f
                            scale = newScale
                            offset = if (newScale <= 1f) Offset.Zero else Offset(
                                (offset.x + pan.x).coerceIn(-maxX, maxX),
                                (offset.y + pan.y).coerceIn(-maxY, maxY),
                            )
                            onZoomChanged(scale > 1f)
                            event.changes.forEach { if (it.positionChanged()) it.consume() }
                        }
                    } while (event.changes.any { it.pressed })
                }
            },
        contentAlignment = Alignment.Center,
    ) {
        val image = bitmap
        if (image != null) {
            Image(
                image.asImageBitmap(), "Foto da OS",
                Modifier.fillMaxSize().graphicsLayer {
                    scaleX = scale; scaleY = scale
                    translationX = offset.x; translationY = offset.y
                },
                contentScale = ContentScale.Fit,
            )
        } else if (failed) {
            Text("Foto indisponível", color = Color.White)
        } else {
            CircularProgressIndicator(color = Color.White)
        }
    }
}
