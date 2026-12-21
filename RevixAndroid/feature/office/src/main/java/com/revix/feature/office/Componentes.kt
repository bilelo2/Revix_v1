package com.revix.feature.office

import android.content.Context
import android.print.PrintAttributes
import android.print.PrintManager
import android.webkit.WebView
import android.webkit.WebViewClient
import androidx.compose.foundation.background
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.ArrowBack
import androidx.compose.material3.*
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.unit.dp

/** A WebView precisa continuar referenciada até o sistema criar o adaptador de impressão. */
private var impressaoAtiva: WebView? = null

/** Abre a impressão do Android (inclui "Salvar como PDF" e impressoras). */
fun imprimirHtml(context: Context, html: String, nome: String) {
    val web = WebView(context)
    web.settings.javaScriptEnabled = false
    web.webViewClient = object : WebViewClient() {
        override fun onPageFinished(view: WebView, url: String?) {
            val manager = context.getSystemService(Context.PRINT_SERVICE) as PrintManager
            manager.print(
                nome, view.createPrintDocumentAdapter(nome),
                PrintAttributes.Builder().setMediaSize(PrintAttributes.MediaSize.ISO_A4).build(),
            )
            impressaoAtiva = null
        }
    }
    impressaoAtiva = web
    web.loadDataWithBaseURL(null, html, "text/html", "utf-8", null)
}

@Composable
fun Tela(
    titulo: String,
    onBack: () -> Unit,
    rodape: @Composable () -> Unit = {},
    conteudo: @Composable (PaddingValues) -> Unit,
) {
    val c = MaterialTheme.colorScheme
    Scaffold(
        containerColor = c.background,
        contentWindowInsets = WindowInsets(0, 0, 0, 0),
        topBar = {
            Surface(color = c.inverseSurface) {
                Column(Modifier.fillMaxWidth()) {
                    Row(Modifier.fillMaxWidth().padding(8.dp), verticalAlignment = Alignment.CenterVertically) {
                        IconButton(onClick = onBack) { Icon(Icons.Default.ArrowBack, "Voltar", tint = c.inverseOnSurface) }
                        Text(titulo, style = MaterialTheme.typography.titleLarge, color = c.inverseOnSurface)
                    }
                    Box(Modifier.fillMaxWidth().height(3.dp).background(c.inversePrimary))
                }
            }
        },
        bottomBar = rodape,
        content = conteudo,
    )
}

@Composable
fun Cartao(titulo: String? = null, conteudo: @Composable ColumnScope.() -> Unit) {
    Surface(color = MaterialTheme.colorScheme.surface, shape = MaterialTheme.shapes.large, shadowElevation = 1.dp) {
        Column(Modifier.fillMaxWidth().padding(14.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            if (titulo != null) Text(titulo, style = MaterialTheme.typography.titleMedium)
            conteudo()
        }
    }
}

@Composable
fun Campo(
    rotulo: String,
    valor: String,
    onChange: (String) -> Unit,
    modifier: Modifier = Modifier.fillMaxWidth(),
    habilitado: Boolean = true,
    linhas: Int = 1,
    teclado: KeyboardType = KeyboardType.Text,
    max: Int = 200,
) {
    OutlinedTextField(
        value = valor, onValueChange = { onChange(it.take(max)) }, label = { Text(rotulo) },
        modifier = modifier, enabled = habilitado, singleLine = linhas == 1, minLines = linhas,
        keyboardOptions = KeyboardOptions(keyboardType = teclado),
        shape = MaterialTheme.shapes.medium,
    )
}

/** Fila rolável de opções de escolha única. */
@Composable
fun Opcoes(opcoes: List<Pair<String, String>>, atual: String, habilitado: Boolean = true, onChange: (String) -> Unit) {
    val c = MaterialTheme.colorScheme
    Row(Modifier.fillMaxWidth().horizontalScroll(rememberScrollState()), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        opcoes.forEach { (id, rotulo) ->
            FilterChip(
                selected = atual == id, enabled = habilitado, onClick = { onChange(id) },
                label = { Text(rotulo, maxLines = 1) },
                colors = FilterChipDefaults.filterChipColors(selectedContainerColor = c.inverseSurface, selectedLabelColor = c.inverseOnSurface),
            )
        }
    }
}

@Composable
fun Aviso(erro: String?, mensagem: String? = null) {
    val c = MaterialTheme.colorScheme
    if (erro != null) {
        Surface(color = c.errorContainer, shape = MaterialTheme.shapes.medium) {
            Text(erro, Modifier.fillMaxWidth().padding(12.dp), color = c.onErrorContainer)
        }
    }
    if (mensagem != null) Text(mensagem, color = c.primary)
}
