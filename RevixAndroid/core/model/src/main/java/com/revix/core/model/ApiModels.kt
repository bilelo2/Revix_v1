package com.revix.core.model

import com.google.gson.annotations.SerializedName

/**
 * DTOs do contrato HTTP do Revix. Todos os campos tem valor padrao: o Gson
 * constroi instancias via construtor sem argumentos e campos ausentes nao
 * devem virar null inesperado.
 */

data class LoginRequest(
    val tenant: String = "",
    val username: String = "",
    val password: String = "",
)

data class RefreshRequest(
    @SerializedName("refresh_token") val refreshToken: String = "",
)

data class ChangePasswordRequest(
    @SerializedName("old_password") val oldPassword: String = "",
    @SerializedName("new_password") val newPassword: String = "",
)

data class LogoutRequest(
    @SerializedName("refresh_token") val refreshToken: String? = null,
)

data class OkResponse(val ok: Boolean = true)

data class TokenPairResponse(
    val token: String = "",
    @SerializedName("refresh_token") val refreshToken: String = "",
    @SerializedName("expires_in") val expiresIn: Long = 0L,
    val user: AuthUser = AuthUser(),
)

data class AuthUser(
    val id: Int = 0,
    val username: String = "",
    val name: String = "",
    val role: String = "",
    val active: Boolean = true,
    @SerializedName("must_change") val mustChange: Boolean = false,
    @SerializedName("tenant_id") val tenantId: Int? = null,
    @SerializedName("tenant_slug") val tenantSlug: String? = null,
    @SerializedName("tenant_nome") val tenantName: String? = null,
    @SerializedName("is_platform") val isPlatform: Boolean = false,
    val permissions: List<String> = emptyList(),
)

data class OrderItem(
    val numero: String = "",
    val status: String = "",
    val data: String = "",
    @SerializedName("veic_marca") val veicMarca: String = "",
    @SerializedName("veic_modelo") val veicModelo: String = "",
    @SerializedName("veic_placa") val veicPlaca: String = "",
    @SerializedName("cliente_nome") val clienteNome: String = "",
    val defeito: String = "",
    val diagnostico: String = "",
    val versao: Int = 0,
    @SerializedName("responsavel_id") val responsavelId: Int? = null,
    @SerializedName("cliente_documento") val clienteDocumento: String? = null,
)

/** Envelope canonico de GET /api/orders — nunca um array solto. */
data class OrdersPage(
    val items: List<OrderItem> = emptyList(),
    val total: Int = 0,
    val limit: Int = 50,
    val offset: Int = 0,
)

/** Whitelist tecnica: nenhum campo financeiro vem do servidor. */
data class TechnicalOrder(
    val numero: String = "",
    val versao: Int = 0,
    val status: String = "",
    val data: String = "",
    @SerializedName("responsavel_id") val responsavelId: Int? = null,
    @SerializedName("cliente_nome") val clienteNome: String = "",
    @SerializedName("veic_marca") val veicMarca: String = "",
    @SerializedName("veic_modelo") val veicModelo: String = "",
    @SerializedName("veic_placa") val veicPlaca: String = "",
    @SerializedName("veic_cor") val veicCor: String = "",
    @SerializedName("veic_km") val veicKm: String = "",
    val defeito: String = "",
    val diagnostico: String = "",
    val fotos: List<String> = emptyList(),
)

data class WorkRequest(
    val diagnostico: String = "",
    val status: String = "",
    val versao: Int = 0,
)

data class PhotoUploadResponse(
    val numero: String = "",
    val fotos: List<String> = emptyList(),
    val total: Int = 0,
)

/** Contagens totais, calculadas pelo servidor no escopo de acesso da sessão. */
data class OrdersSummary(
    val counts: Map<String, Int> = emptyMap(),
    val total: Int = 0,
)
