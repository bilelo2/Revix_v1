package com.revix.feature.office

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

class FormatosTest {
    @Test
    fun `le numeros no formato brasileiro e americano`() {
        assertEquals(1234.56, Formatos.numero("R$ 1.234,56")!!, 0.001)
        assertEquals(1234.56, Formatos.numero("1234.56")!!, 0.001)
        assertNull(Formatos.numero("abc"))
        assertNull(Formatos.numero(""))
    }

    @Test
    fun `desconto nunca passa do subtotal`() {
        val pecas = listOf(Linha("a", 2.0, 100.0))
        assertEquals(180.0, Formatos.total(pecas, emptyList(), "percentual", 10.0), 0.001)
        assertEquals(0.0, Formatos.total(pecas, emptyList(), "valor", 999.0), 0.001)
    }

    @Test
    fun `saldo desconta apenas recebimentos da propria OS`() {
        val os = OsCompleta(numero = "1", total = 300.0)
        val pagos = listOf(Recebimento(numeroOs = "1", valor = 100.0), Recebimento(numeroOs = "2", valor = 50.0))
        assertEquals(200.0, Formatos.saldo(os, pagos), 0.001)
    }

    @Test
    fun `linha incompleta invalida o formulario`() {
        assertNull(linhasValidas(listOf(LinhaForm("Filtro", "0", "10"))))
        assertEquals(1, linhasValidas(listOf(LinhaForm("Filtro", "1", "10,5"), LinhaForm()))!!.size)
    }
}
