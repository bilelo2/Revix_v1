package com.revix.feature.office

import java.text.NumberFormat
import java.time.LocalDate
import java.time.format.DateTimeFormatter
import java.util.Locale
import kotlin.math.max
import kotlin.math.min
import kotlin.math.roundToLong

/** Regras puras de formatação e cálculo (testáveis sem Android). */
object Formatos {
    private val br = Locale("pt", "BR")

    fun moeda(valor: Double): String = NumberFormat.getCurrencyInstance(br).format(valor).replace('\u00a0', ' ')

    /** Aceita "1.234,56", "1234.56" e "12"; null se não for número. */
    fun numero(texto: String): Double? {
        val limpo = texto.trim().replace("R$", "").replace(" ", "")
        if (limpo.isEmpty()) return null
        val normal = if (limpo.contains(',')) limpo.replace(".", "").replace(',', '.') else limpo
        return normal.toDoubleOrNull()?.takeIf { it.isFinite() }
    }

    fun editavel(valor: Double): String =
        if (valor == valor.toLong().toDouble()) valor.toLong().toString() else valor.toString().replace('.', ',')

    fun dataBr(iso: String): String =
        runCatching { LocalDate.parse(iso.take(10)).format(DateTimeFormatter.ofPattern("dd/MM/yyyy")) }.getOrDefault(iso)

    fun hoje(): String = LocalDate.now().format(DateTimeFormatter.ofPattern("dd/MM/yyyy"))

    private fun centavos(valor: Double) = (valor * 100).roundToLong() / 100.0

    /** Mesma regra do servidor: desconto nunca passa do subtotal. */
    fun total(pecas: List<Linha>, servicos: List<Linha>, tipo: String, desconto: Double): Double {
        val subtotal = (pecas + servicos).sumOf { centavos(it.qtd * it.valorUnitario) }
        val bruto = max(0.0, desconto)
        val aplicado = min(subtotal, if (tipo == "percentual") subtotal * min(bruto, 100.0) / 100 else bruto)
        return centavos(max(0.0, subtotal - aplicado))
    }

    fun saldo(os: OsCompleta, recebimentos: List<Recebimento>): Double =
        max(0.0, centavos(os.total - recebimentos.filter { it.numeroOs == os.numero }.sumOf { it.valor }))
}
