package com.revix.core.common

/** Cores de badge por status da OS (espelha .status do app web). ARGB. */
data class StatusColors(val background: Long, val content: Long)

object StatusPalette {
    private val green = StatusColors(0xFFE4F9ED, 0xFF0F6C3D)
    private val gray = StatusColors(0xFFEDF1F6, 0xFF4A586B)
    private val blue = StatusColors(0xFFE6F0FF, 0xFF2862BB)
    private val orange = StatusColors(0xFFFFF2DE, 0xFF855410)
    private val purple = StatusColors(0xFFF0EBFF, 0xFF6B4CBE)

    fun of(status: String): StatusColors = when (status) {
        "FINALIZADA" -> green
        "ORÇAMENTO" -> gray
        "PRONTO" -> blue
        "AGUARDANDO PEÇA" -> orange
        else -> purple // APROVADO, EM EXECUÇÃO e demais
    }
}
