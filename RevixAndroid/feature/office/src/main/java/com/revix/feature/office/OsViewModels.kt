package com.revix.feature.office

import androidx.lifecycle.SavedStateHandle
import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.revix.core.common.AppDispatchers
import com.revix.core.network.ApiService
import com.revix.core.network.safeApiCall
import com.revix.core.security.SessionManager
import com.revix.feature.work.PhotoLoader
import dagger.hilt.android.lifecycle.HiltViewModel
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import javax.inject.Inject

data class OsUi(
    val os: OsCompleta? = null,
    val ocupado: Boolean = false,
    val erro: String? = null,
    val documento: Pair<String, String>? = null,
)

@HiltViewModel
class OsViewModel @Inject constructor(
    savedState: SavedStateHandle,
    private val office: OfficeApi,
    val photoLoader: PhotoLoader,
    session: SessionManager,
    private val api: ApiService,
    private val dispatchers: AppDispatchers,
) : ViewModel() {

    val numero: String = savedState.get<String>("numero").orEmpty()
    val podeEditar = session.snapshot()?.user?.permissions.orEmpty().contains("os.write")
    private val _ui = MutableStateFlow(OsUi())
    val ui = _ui.asStateFlow()

    private fun executar(bloco: suspend () -> Unit) {
        _ui.update { it.copy(ocupado = true, erro = null) }
        viewModelScope.launch(dispatchers.io) {
            runCatching { safeApiCall { bloco() } }
                .onFailure { e -> _ui.update { it.copy(erro = e.message ?: "Falha na operação.") } }
            _ui.update { it.copy(ocupado = false) }
        }
    }

    fun carregar() = executar {
        val os = office.os(numero)
        _ui.update { it.copy(os = os) }
    }

    fun removerFoto(identificador: String) = executar {
        api.removePhoto(numero, identificador.substringAfterLast('/'))
        val os = office.os(numero)
        _ui.update { it.copy(os = os) }
    }

    fun imprimir() = executar {
        val html = office.documento(numero, "os").use { it.string() }
        _ui.update { it.copy(documento = "OS $numero" to html) }
    }

    fun documentoEntregue() = _ui.update { it.copy(documento = null) }
}

data class LinhaForm(val descricao: String = "", val qtd: String = "1", val valor: String = "")

data class FormUi(
    val carregado: Boolean = false,
    val versao: Int = 0,
    val clienteNome: String = "",
    val clienteTel: String = "",
    val marca: String = "",
    val modelo: String = "",
    val placa: String = "",
    val cor: String = "",
    val km: String = "",
    val defeito: String = "",
    val diagnostico: String = "",
    val observacoes: String = "",
    val status: String = "ORÇAMENTO",
    val pecas: List<LinhaForm> = emptyList(),
    val servicos: List<LinhaForm> = emptyList(),
    val descontoTipo: String = "valor",
    val desconto: String = "",
    val ocupado: Boolean = false,
    val erro: String? = null,
    val salvo: String? = null,
)

/** Converte as linhas do formulário; null quando alguma tem número inválido. */
fun linhasValidas(linhas: List<LinhaForm>): List<Linha>? =
    linhas.filter { it.descricao.isNotBlank() || it.valor.isNotBlank() }.map {
        val qtd = Formatos.numero(it.qtd)
        val valor = if (it.valor.isBlank()) 0.0 else Formatos.numero(it.valor)
        if (it.descricao.isBlank() || qtd == null || qtd <= 0 || valor == null || valor < 0) return null
        Linha(it.descricao.trim(), qtd, valor)
    }

@HiltViewModel
class OsFormViewModel @Inject constructor(
    savedState: SavedStateHandle,
    private val office: OfficeApi,
    session: SessionManager,
    private val dispatchers: AppDispatchers,
) : ViewModel() {

    val numero: String = savedState.get<String>("numero").orEmpty()
    val podeFinalizar = session.snapshot()?.user?.permissions.orEmpty().contains("os.close")
    private val _ui = MutableStateFlow(FormUi(carregado = numero.isBlank()))
    val ui = _ui.asStateFlow()

    init {
        if (numero.isNotBlank()) carregar()
    }

    fun carregar() = executar {
        val os = office.os(numero)
        fun form(linhas: List<Linha>) = linhas.map {
            LinhaForm(it.descricao, Formatos.editavel(it.qtd), Formatos.editavel(it.valorUnitario))
        }
        _ui.update {
            it.copy(
                carregado = true, versao = os.versao, clienteNome = os.clienteNome, clienteTel = os.clienteTel,
                marca = os.veicMarca, modelo = os.veicModelo, placa = os.veicPlaca, cor = os.veicCor, km = os.veicKm,
                defeito = os.defeito, diagnostico = os.diagnostico, observacoes = os.observacoes, status = os.status,
                pecas = form(os.pecas), servicos = form(os.servicos), descontoTipo = os.descontoTipo,
                desconto = if (os.descontoValor > 0) Formatos.editavel(os.descontoValor) else "",
            )
        }
    }

    fun mudar(transformar: (FormUi) -> FormUi) = _ui.update { transformar(it).copy(erro = null) }

    private fun executar(bloco: suspend () -> Unit) {
        _ui.update { it.copy(ocupado = true, erro = null) }
        viewModelScope.launch(dispatchers.io) {
            runCatching { safeApiCall { bloco() } }
                .onFailure { e -> _ui.update { it.copy(erro = e.message ?: "Falha na operação.") } }
            _ui.update { it.copy(ocupado = false) }
        }
    }

    fun salvar() {
        val f = _ui.value
        if (f.ocupado) return
        val pecas = linhasValidas(f.pecas)
        val servicos = linhasValidas(f.servicos)
        val desconto = if (f.desconto.isBlank()) 0.0 else Formatos.numero(f.desconto)
        val problema = when {
            f.clienteNome.isBlank() -> "Informe o nome do cliente."
            pecas == null || servicos == null -> "Confira descrição, quantidade e valor das peças e serviços."
            desconto == null || desconto < 0 -> "Desconto inválido."
            else -> null
        }
        if (problema != null || pecas == null || servicos == null || desconto == null) {
            _ui.update { it.copy(erro = problema) }
            return
        }
        val corpo = mutableMapOf<String, Any>(
            "cliente_nome" to f.clienteNome.trim(), "cliente_tel" to f.clienteTel, "veic_marca" to f.marca,
            "veic_modelo" to f.modelo, "veic_placa" to f.placa.uppercase(), "veic_cor" to f.cor, "veic_km" to f.km,
            "defeito" to f.defeito, "diagnostico" to f.diagnostico, "observacoes" to f.observacoes,
            "status" to f.status, "pecas_lista" to pecas, "servicos_lista" to servicos,
            "desconto_tipo" to f.descontoTipo, "desconto_valor" to desconto,
        )
        executar {
            val salvo = if (numero.isBlank()) {
                office.criarOs(corpo)
            } else {
                office.alterarOs(numero, corpo + ("versao" to f.versao))
            }
            _ui.update { it.copy(salvo = salvo.numero) }
        }
    }
}
