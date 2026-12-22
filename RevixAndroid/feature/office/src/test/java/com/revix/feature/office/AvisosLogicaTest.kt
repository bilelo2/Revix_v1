package com.revix.feature.office

import org.junit.Assert.assertEquals
import org.junit.Test

class AvisosLogicaTest {
    private fun a(id: Int, lida: Boolean = false) = Aviso(id = id, titulo = "A$id", lida = lida)

    @Test fun primeiraVezNaoNotificaNada() {
        assertEquals(emptyList<Aviso>(), AvisosLogica.paraNotificar(listOf(a(3), a(2)), null))
        assertEquals(3, AvisosLogica.maiorId(listOf(a(3), a(2))))
    }

    @Test fun soNotificaOsNovosNaoLidosEmOrdem() {
        val r = AvisosLogica.paraNotificar(listOf(a(5), a(4, lida = true), a(3), a(2)), 2)
        assertEquals(listOf(3, 5), r.map { it.id })
    }

    @Test fun semNovosNaoNotifica() {
        assertEquals(emptyList<Aviso>(), AvisosLogica.paraNotificar(listOf(a(2)), 2))
        assertEquals(0, AvisosLogica.maiorId(emptyList()))
    }
}
