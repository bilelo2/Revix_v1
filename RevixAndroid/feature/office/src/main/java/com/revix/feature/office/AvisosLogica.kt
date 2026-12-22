package com.revix.feature.office

/** Regras puras do aviso no Android (testáveis sem Android). */
object AvisosLogica {
    /**
     * Quais avisos viram notificação do sistema. Na primeira vez (sem marca
     * anterior) nada é notificado: só se anota até onde o servidor já foi.
     */
    fun paraNotificar(itens: List<Aviso>, ultimoId: Int?): List<Aviso> =
        if (ultimoId == null) emptyList() else itens.filter { it.id > ultimoId && !it.lida }.sortedBy { it.id }

    fun maiorId(itens: List<Aviso>): Int = itens.maxOfOrNull { it.id } ?: 0
}
