package com.revix.feature.office

import com.google.gson.annotations.SerializedName

/** Modelos das telas de escritório e do checklist. Todos com padrão (exigência do Gson). */

data class Linha(
    val descricao: String = "",
    val qtd: Double = 1.0,
    @SerializedName("valor_unitario") val valorUnitario: Double = 0.0,
)

data class OsCompleta(
    val numero: String = "",
    val versao: Int = 0,
    val status: String = "ORÇAMENTO",
    val data: String = "",
    @SerializedName("cliente_nome") val clienteNome: String = "",
    @SerializedName("cliente_tel") val clienteTel: String = "",
    @SerializedName("veic_marca") val veicMarca: String = "",
    @SerializedName("veic_modelo") val veicModelo: String = "",
    @SerializedName("veic_placa") val veicPlaca: String = "",
    @SerializedName("veic_cor") val veicCor: String = "",
    @SerializedName("veic_km") val veicKm: String = "",
    val defeito: String = "",
    val diagnostico: String = "",
    val observacoes: String = "",
    @SerializedName("pecas_lista") val pecas: List<Linha> = emptyList(),
    @SerializedName("servicos_lista") val servicos: List<Linha> = emptyList(),
    @SerializedName("desconto_tipo") val descontoTipo: String = "valor",
    @SerializedName("desconto_valor") val descontoValor: Double = 0.0,
    val total: Double = 0.0,
    val fotos: List<String> = emptyList(),
)

data class PaginaOs(val items: List<OsCompleta> = emptyList(), val total: Int = 0)

data class CatalogoItem(val n: Int = 0, val nome: String = "")
data class CatalogoGrupo(val nome: String = "", val itens: List<CatalogoItem> = emptyList())
data class CatalogoSecao(val codigo: String = "", val titulo: String = "", val grupos: List<CatalogoGrupo> = emptyList())
data class Catalogo(val secoes: List<CatalogoSecao> = emptyList(), val conclusoes: Map<String, String> = emptyMap())

data class ItemChk(val estado: String = "", val obs: String = "", val local: String = "")
data class ExtraChk(val estado: String = "", val obs: String = "", val local: String = "", val secao: String = "", val nome: String = "")
data class FotoChk(val ident: String = "", val tipo: String = "entrada", val legenda: String = "", val item: Int? = null)
data class Dtc(val codigo: String = "", val modulo: String = "", val descricao: String = "", val acao: String = "")
data class Plano(val item: String = "", val servico: String = "", val prioridade: String = "", val prazo: String = "")
data class Rodagem(
    val realizado: Boolean? = null,
    val motivo: String = "",
    @SerializedName("km_inicial") val kmInicial: String = "",
    @SerializedName("km_final") val kmFinal: String = "",
    val responsavel: String = "",
)
data class Identificacao(
    @SerializedName("ano_modelo") val anoModelo: String = "",
    val motor: String = "",
    val combustivel: String = "",
    val cambio: String = "",
    @SerializedName("nivel_combustivel") val nivelCombustivel: String = "",
    val entrada: String = "",
    val queixa: String = "",
)

data class Dados(
    val status: String = "RASCUNHO",
    val tecnico: String = "",
    val identificacao: Identificacao = Identificacao(),
    val itens: Map<String, ItemChk> = emptyMap(),
    val extras: List<ExtraChk> = emptyList(),
    val fotos: List<FotoChk> = emptyList(),
    val medicoes: Map<String, String> = emptyMap(),
    val dtcs: List<Dtc> = emptyList(),
    val rodagem: Rodagem = Rodagem(),
    val plano: List<Plano> = emptyList(),
    val conclusao: String = "",
    val observacoes: String = "",
    val restricoes: String = "",
    @SerializedName("medicoes_adicionais") val medicoesAdicionais: String = "",
)

data class ChecklistResposta(val os: OsCompleta = OsCompleta(), val versao: Int = 0, val dados: Dados = Dados())
data class ChecklistCorpo(val versao: Int, val dados: Dados)
data class ChecklistSalvo(val versao: Int = 0)

data class Resumo(
    @SerializedName("faturamento_os") val faturamento: Double = 0.0,
    @SerializedName("recebido_os") val recebido: Double = 0.0,
    @SerializedName("outras_entradas") val outrasEntradas: Double = 0.0,
    val custos: Double = 0.0,
    val tributos: Double = 0.0,
    @SerializedName("saldo_caixa") val saldo: Double = 0.0,
    @SerializedName("a_receber") val aReceber: Double = 0.0,
)
data class ResumoResposta(val summary: Resumo = Resumo())
data class Lancamento(val id: Int = 0, val data: String = "", val tipo: String = "", val categoria: String = "", val descricao: String = "", val valor: Double = 0.0)
data class Recebimento(val id: Int = 0, @SerializedName("numero_os") val numeroOs: String = "", val valor: Double = 0.0, val data: String = "", val metodo: String = "")
data class Conta(
    val id: Int = 0,
    val descricao: String = "",
    val favorecido: String = "",
    val categoria: String = "Outros",
    val valor: Double = 0.0,
    val vencimento: String = "",
    val situacao: String = "",
)

data class NovoRecebimento(@SerializedName("numero_os") val numeroOs: String, val valor: Double, val data: String, val metodo: String, val chave: String)
data class NovoLancamento(val tipo: String, val categoria: String, val descricao: String, val valor: Double, val data: String)
data class NovaConta(val descricao: String, val favorecido: String, val categoria: String, val valor: Double, val vencimento: String)
data class Baixa(@SerializedName("data_pagamento") val dataPagamento: String)

data class EstoqueItem(
    val id: Int = 0,
    val codigo: String = "",
    val nome: String = "",
    val unidade: String = "un",
    val minimo: Double = 0.0,
    val ativo: Boolean = true,
    val saldo: Double = 0.0,
    // Ausentes para quem não vê preços (mecânico).
    @SerializedName("preco_compra") val precoCompra: Double? = null,
    @SerializedName("preco_venda") val precoVenda: Double? = null,
)
data class NovoMovimento(
    @SerializedName("item_id") val itemId: Int,
    val tipo: String,
    val quantidade: Double,
    val motivo: String,
    @SerializedName("os_numero") val osNumero: String = "",
)
data class NotaItem(
    @SerializedName("item_id") val itemId: Int,
    val quantidade: Double,
    @SerializedName("preco_unitario") val precoUnitario: Double,
)
data class NovaNota(
    val fornecedor: String,
    val numero: String,
    val serie: String,
    @SerializedName("data_emissao") val dataEmissao: String,
    @SerializedName("data_entrada") val dataEntrada: String,
    @SerializedName("valor_total") val valorTotal: Double,
    val itens: List<NotaItem>,
)

data class Aviso(
    val id: Int = 0,
    val tipo: String = "",
    val titulo: String = "",
    val texto: String = "",
    @SerializedName("os_numero") val osNumero: String = "",
    @SerializedName("criada_em") val criadaEm: String? = null,
    val lida: Boolean = false,
)
data class Conversa(
    val id: Int = 0,
    val assunto: String = "",
    val categoria: String = "duvida",
    val status: String = "aberto",
    @SerializedName("atualizada_em") val atualizadaEm: String? = null,
    @SerializedName("nao_lida_oficina") val naoLida: Boolean = false,
    val mensagens: List<MensagemSuporte> = emptyList(),
)
data class MensagemSuporte(
    val id: Int = 0,
    @SerializedName("autor_tipo") val autorTipo: String = "",
    val autor: String = "",
    val texto: String = "",
    @SerializedName("criada_em") val criadaEm: String? = null,
)
data class NovaConversa(val assunto: String, val categoria: String, val texto: String)
data class NovaMensagem(val texto: String)
data class Assinatura(
    val situacao: String = "",
    @SerializedName("dias_para_vencer") val diasParaVencer: Int? = null,
    @SerializedName("bloquear_atraso") val bloquearAtraso: Boolean = false,
)

data class AvisosResposta(val itens: List<Aviso> = emptyList(), @SerializedName("nao_lidas") val naoLidas: Int = 0)
