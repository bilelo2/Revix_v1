package com.revix.feature.office

import android.net.Uri
import androidx.lifecycle.SavedStateHandle
import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.revix.core.common.AppDispatchers
import com.revix.core.network.ApiService
import com.revix.core.network.safeApiCall
import com.revix.core.security.SessionManager
import com.revix.feature.work.PhotoLoader
import com.revix.feature.work.PhotoManager
import dagger.hilt.android.lifecycle.HiltViewModel
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.MultipartBody
import okhttp3.RequestBody.Companion.asRequestBody
import java.io.File
import javax.inject.Inject

data class ChecklistUi(
    val catalogo: Catalogo? = null,
    val os: OsCompleta? = null,
    val dados: Dados = Dados(),
    val versao: Int = 0,
    val alterado: Boolean = false,
    val ocupado: Boolean = false,
    val erro: String? = null,
    val mensagem: String? = null,
    val documento: Pair<String, String>? = null,
)

@HiltViewModel
class ChecklistViewModel @Inject constructor(
    savedState: SavedStateHandle,
    private val office: OfficeApi,
    private val api: ApiService,
    private val photoManager: PhotoManager,
    val photoLoader: PhotoLoader,
    private val session: SessionManager,
    private val dispatchers: AppDispatchers,
) : ViewModel() {

    val numero: String = savedState.get<String>("numero").orEmpty()
    private val user = session.snapshot()?.user
    private val temPermissao = user?.permissions.orEmpty().any { it == "os.write" || it == "os.work" }
    /** O mecânico consulta o checklist de OS finalizada, mas não altera. */
    val podeEditar: Boolean
        get() = temPermissao && !(user?.role == "mecanico" && _ui.value.os?.status == "FINALIZADA")
    val podeOrcar = user?.permissions.orEmpty().contains("os.write")
    val veValores = user?.role != "mecanico"

    private val _ui = MutableStateFlow(ChecklistUi())
    val ui = _ui.asStateFlow()
    private var captura: File? = null

    init {
        carregar()
    }

    private fun executar(bloco: suspend () -> Unit) {
        _ui.update { it.copy(ocupado = true, erro = null, mensagem = null) }
        viewModelScope.launch(dispatchers.io) {
            runCatching { safeApiCall { bloco() } }
                .onFailure { e -> _ui.update { it.copy(erro = e.message ?: "Falha na operação.") } }
            _ui.update { it.copy(ocupado = false) }
        }
    }

    fun carregar() = executar {
        val catalogo = office.catalogo()
        val resposta = office.checklist(numero)
        var dados = resposta.dados
        if (resposta.versao == 0 && dados.tecnico.isBlank() && user?.role == "mecanico") {
            dados = dados.copy(tecnico = user.name)
        }
        _ui.update {
            it.copy(catalogo = catalogo, os = resposta.os, dados = dados, versao = resposta.versao, alterado = false)
        }
    }

    fun mudar(transformar: (Dados) -> Dados) {
        _ui.update { it.copy(dados = transformar(it.dados), alterado = true, mensagem = null) }
    }

    private suspend fun gravar() {
        val estado = _ui.value
        val limpo = estado.dados.copy(
            itens = estado.dados.itens.filterValues { it.estado.isNotBlank() || it.obs.isNotBlank() || it.local.isNotBlank() },
            extras = estado.dados.extras.filter { it.nome.isNotBlank() },
        )
        val salvo = office.salvarChecklist(numero, ChecklistCorpo(estado.versao, limpo))
        _ui.update { it.copy(versao = salvo.versao, dados = limpo, alterado = false) }
    }

    fun salvar() = executar {
        gravar()
        _ui.update { it.copy(mensagem = "Checklist salvo.") }
    }

    /** Salva o que estiver pendente antes de gerar o documento, que vem do servidor. */
    fun gerar(tipo: String) = executar {
        if (_ui.value.alterado && podeEditar) gravar()
        val html = office.documento(numero, tipo).use { it.string() }
        _ui.update { it.copy(documento = "OS $numero - $tipo" to html) }
    }

    fun documentoEntregue() = _ui.update { it.copy(documento = null) }

    fun orcar(descricao: String, peca: Boolean, qtd: Double, valor: Double) = executar {
        val atual = office.os(numero)
        val chave = if (peca) "pecas_lista" else "servicos_lista"
        val lista = (if (peca) atual.pecas else atual.servicos) + Linha(descricao, qtd, valor)
        office.alterarOs(numero, mapOf("versao" to atual.versao, chave to lista))
        _ui.update { it.copy(mensagem = "Incluído no orçamento da OS.") }
    }

    fun prepararCaptura(): Uri {
        val (uri, file) = photoManager.createCaptureUri()
        captura = file
        return uri
    }

    fun capturaConcluida(ok: Boolean, tipo: String) {
        val file = captura
        captura = null
        if (!ok || file == null) return
        executar {
            val foto = photoManager.adoptCaptured(file, numero, session.tenantKey().orEmpty())
            enviar(foto?.path, tipo)
        }
    }

    fun daGaleria(uri: Uri, tipo: String) = executar {
        val foto = photoManager.adoptFromGallery(uri, numero, session.tenantKey().orEmpty())
        enviar(foto?.path, tipo)
    }

    private suspend fun enviar(caminho: String?, tipo: String) {
        val path = caminho ?: throw IllegalStateException("Não foi possível ler a imagem.")
        try {
            val arquivo = File(path)
            val parte = MultipartBody.Part.createFormData(
                "files", arquivo.name, arquivo.asRequestBody("image/jpeg".toMediaType()),
            )
            val antes = _ui.value.os?.fotos.orEmpty().toSet()
            val resposta = api.uploadPhotos(numero, listOf(parte))
            val novas = resposta.fotos.filter { it !in antes }.map { FotoChk(ident = it, tipo = tipo) }
            _ui.update { it.copy(os = it.os?.copy(fotos = resposta.fotos)) }
            mudar { it.copy(fotos = it.fotos + novas) }
            withContext(dispatchers.io) { gravar() }
            _ui.update { it.copy(mensagem = "Foto anexada. Escreva a legenda e salve.") }
        } finally {
            photoManager.deleteFile(path)
        }
    }
}
