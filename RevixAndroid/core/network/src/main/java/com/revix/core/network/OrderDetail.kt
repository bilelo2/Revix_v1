package com.revix.core.network

import com.revix.core.model.OrderItem
import com.revix.core.model.TechnicalOrder

/** `/technical` é restrito ao mecânico responsável; os demais papéis usam o detalhe geral. */
const val ROLE_MECANICO = "mecanico"

fun TechnicalOrder.asOrderItem() = OrderItem(
    numero = numero, status = status, data = data,
    veicMarca = veicMarca, veicModelo = veicModelo, veicPlaca = veicPlaca,
    clienteNome = clienteNome, veicCor = veicCor, veicKm = veicKm,
    defeito = defeito, diagnostico = diagnostico, versao = versao,
    responsavelId = responsavelId, fotos = fotos,
)

suspend fun ApiService.orderDetail(numero: String, role: String?): OrderItem =
    if (role == ROLE_MECANICO) technical(numero).asOrderItem() else order(numero)
