package com.revix.core.network

import okhttp3.HttpUrl
import okhttp3.HttpUrl.Companion.toHttpUrlOrNull

/** Identificador remoto de foto: `<tenant_id>/<arquivo>`. */
data class PhotoRef(val tenant: String, val file: String) {
    val identifier: String get() = "$tenant/$file"
}

/**
 * Constrói a URL autenticada de uma foto remota. Regras de segurança:
 * - o identificador precisa ter EXATAMENTE `<tenant>/<arquivo>` (uma barra);
 * - segmentos só aceitam [A-Za-z0-9._-], sem '..', sem iniciar com '.';
 * - o tenant do identificador precisa ser o da sessão atual (nunca monta URL
 *   de outra oficina);
 * - a base precisa ser https (http só para loopback/emulador, em dev).
 */
object PhotoUrls {
    private val SEGMENT = Regex("^[A-Za-z0-9][A-Za-z0-9._-]{0,254}$")
    private val LOCAL_HOSTS = setOf("localhost", "127.0.0.1", "10.0.2.2")

    fun parse(identifier: String): PhotoRef? {
        val parts = identifier.split("/")
        if (parts.size != 2) return null
        val (tenant, file) = parts
        if (!SEGMENT.matches(tenant) || !SEGMENT.matches(file)) return null
        if (tenant.contains("..") || file.contains("..")) return null
        return PhotoRef(tenant, file)
    }

    /**
     * @param sessionTenants chaves aceitas da sessão atual (id numérico e/ou slug).
     * @return URL ou null se o identificador/base/tenant for inválido.
     */
    fun build(baseUrl: String, identifier: String, sessionTenants: Collection<String>): HttpUrl? {
        val ref = parse(identifier) ?: return null
        if (sessionTenants.none { it.isNotBlank() && it == ref.tenant }) return null
        val base = baseUrl.toHttpUrlOrNull() ?: return null
        if (!base.isHttps && base.host !in LOCAL_HOSTS) return null
        return base.newBuilder()
            .addPathSegment("api")
            .addPathSegment("photos")
            .addPathSegment(ref.tenant)
            .addPathSegment(ref.file)
            .build()
    }
}
