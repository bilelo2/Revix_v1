package com.revix.core.database

import com.revix.core.model.OrderItem
import com.revix.core.model.TechnicalOrder

fun OrderItem.toEntity(tenant: String) = OrderEntity(
    tenantId = tenant,
    numero = numero,
    status = status,
    data = data,
    clienteNome = clienteNome,
    veicMarca = veicMarca,
    veicModelo = veicModelo,
    veicPlaca = veicPlaca,
    veicCor = veicCor,
    veicKm = veicKm,
    defeito = defeito,
    diagnostico = diagnostico,
    versao = versao,
    responsavelId = responsavelId,
    fotos = fotos.toPhotoBlob(),
)

fun TechnicalOrder.toEntity(tenant: String) = OrderEntity(
    tenantId = tenant,
    numero = numero,
    status = status,
    data = data,
    clienteNome = clienteNome,
    veicMarca = veicMarca,
    veicModelo = veicModelo,
    veicPlaca = veicPlaca,
    veicCor = veicCor,
    veicKm = veicKm,
    defeito = defeito,
    diagnostico = diagnostico,
    versao = versao,
    responsavelId = responsavelId,
    fotos = fotos.toPhotoBlob(),
)

fun List<String>.toPhotoBlob(): String = joinToString("\n")

fun OrderEntity.photoPaths(): List<String> = fotos.split("\n").filter { it.isNotBlank() }
