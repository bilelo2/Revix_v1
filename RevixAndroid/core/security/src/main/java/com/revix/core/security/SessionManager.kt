package com.revix.core.security

import android.content.Context
import android.content.SharedPreferences
import androidx.security.crypto.EncryptedSharedPreferences
import androidx.security.crypto.MasterKey
import com.google.gson.Gson
import com.google.gson.reflect.TypeToken
import com.revix.core.model.AuthUser
import com.revix.core.model.TokenPairResponse
import dagger.hilt.android.qualifiers.ApplicationContext
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import javax.inject.Inject
import javax.inject.Singleton

interface TokenProvider {
    fun accessToken(): String?
    fun refreshToken(): String?
    fun saveTokens(token: String, refreshToken: String, expiresIn: Long)
    fun clearTokens()
    fun onAuthExpired()
}

data class StoredSession(
    val accessToken: String,
    val refreshToken: String?,
    val expiresAtMillis: Long,
    val user: AuthUser,
) {
    /** Chave de isolamento usada em TODAS as entidades do Room. */
    fun tenantKey(): String? = tenantKeyOf(user)

    companion object {
        /** Mesma regra para a sessão corrente e para o tenant persistido. */
        fun tenantKeyOf(user: AuthUser): String? = user.tenantSlug?.takeIf { it.isNotBlank() }
            ?: user.tenantId?.takeIf { it > 0 }?.toString()
    }
}

/**
 * Unico lugar onde tokens sao gravados. Keystore + EncryptedSharedPreferences.
 * NUNCA guarda senha — nem provisoria, nem definitiva.
 */
@Singleton
class SessionManager @Inject constructor(
    @ApplicationContext context: Context,
) : TokenProvider {

    private val gson = Gson()
    private val permissionsType = TypeToken.getParameterized(List::class.java, String::class.java).type

    private val masterKey: MasterKey by lazy {
        MasterKey.Builder(context)
            .setKeyScheme(MasterKey.KeyScheme.AES256_GCM)
            .build()
    }

    private val prefs: SharedPreferences by lazy {
        EncryptedSharedPreferences.create(
            context,
            "revix_secure_session",
            masterKey,
            EncryptedSharedPreferences.PrefKeyEncryptionScheme.AES256_SIV,
            EncryptedSharedPreferences.PrefValueEncryptionScheme.AES256_GCM,
        )
    }

    private val _authExpired = MutableStateFlow(false)
    val authExpired: StateFlow<Boolean> = _authExpired.asStateFlow()

    private val _changes = MutableStateFlow(0)
    val changes: StateFlow<Int> = _changes.asStateFlow()

    private fun bump() {
        _changes.value++
    }

    override fun accessToken(): String? = prefs.getString(KEY_TOKEN, null)?.takeIf { it.isNotBlank() }

    override fun refreshToken(): String? = prefs.getString(KEY_REFRESH, null)?.takeIf { it.isNotBlank() }

    fun expiresAt(): Long = prefs.getLong(KEY_EXPIRES_AT, 0L)

    fun tenantKey(): String? = snapshot()?.tenantKey()

    /**
     * Ultima oficina conhecida: sobrevive a clear() para detectar troca de
     * oficina mesmo depois de sessao expirada, sem descartar a outbox local.
     */
    fun lastTenantKey(): String? = prefs.getString(KEY_LAST_TENANT, null)

    fun mustChange(): Boolean = snapshot()?.user?.mustChange == true

    fun isLoggedIn(): Boolean = accessToken() != null

    fun snapshot(): StoredSession? {
        val token = accessToken() ?: return null
        val tenantId = prefs.getString(KEY_TENANT_ID, null)?.toIntOrNull()
        val permissions = runCatching {
            gson.fromJson<List<String>>(prefs.getString(KEY_PERMISSIONS, "[]"), permissionsType)
        }.getOrDefault(emptyList())
        return StoredSession(
            accessToken = token,
            refreshToken = refreshToken(),
            expiresAtMillis = expiresAt(),
            user = AuthUser(
                id = prefs.getInt(KEY_USER_ID, 0),
                username = prefs.getString(KEY_USERNAME, "") ?: "",
                name = prefs.getString(KEY_NAME, "") ?: "",
                role = prefs.getString(KEY_ROLE, "") ?: "",
                active = prefs.getBoolean(KEY_ACTIVE, true),
                mustChange = prefs.getBoolean(KEY_MUST_CHANGE, false),
                tenantId = tenantId,
                tenantSlug = prefs.getString(KEY_TENANT_SLUG, null),
                tenantName = prefs.getString(KEY_TENANT_NAME, null),
                isPlatform = prefs.getBoolean(KEY_IS_PLATFORM, false),
                permissions = permissions.orEmpty(),
            ),
        )
    }

    fun saveSession(pair: TokenPairResponse) {
        val user = pair.user
        prefs.edit()
            .putString(KEY_TOKEN, pair.token)
            .putString(KEY_REFRESH, pair.refreshToken)
            .putLong(KEY_EXPIRES_AT, System.currentTimeMillis() + pair.expiresIn * 1000L)
            .putInt(KEY_USER_ID, user.id)
            .putString(KEY_USERNAME, user.username)
            .putString(KEY_NAME, user.name)
            .putString(KEY_ROLE, user.role)
            .putBoolean(KEY_ACTIVE, user.active)
            .putBoolean(KEY_MUST_CHANGE, user.mustChange)
            .putString(KEY_TENANT_ID, user.tenantId?.toString())
            .putString(KEY_TENANT_SLUG, user.tenantSlug)
            .putString(KEY_TENANT_NAME, user.tenantName)
            .putBoolean(KEY_IS_PLATFORM, user.isPlatform)
            .putString(KEY_PERMISSIONS, gson.toJson(user.permissions))
            .putString(KEY_LAST_TENANT, StoredSession.tenantKeyOf(user))
            .apply()
        _authExpired.value = false
        bump()
    }

    fun updateUser(user: AuthUser) {
        prefs.edit()
            .putBoolean(KEY_MUST_CHANGE, user.mustChange)
            .putString(KEY_NAME, user.name)
            .putString(KEY_ROLE, user.role)
            .putString(KEY_PERMISSIONS, gson.toJson(user.permissions))
            .apply()
        bump()
    }

    /** 200 de /auth/password é autoritativo, mesmo se /me falhar depois. */
    fun markPasswordChanged() {
        prefs.edit().putBoolean(KEY_MUST_CHANGE, false).apply()
        bump()
    }

    override fun saveTokens(token: String, refreshToken: String, expiresIn: Long) {
        prefs.edit()
            .putString(KEY_TOKEN, token)
            .putString(KEY_REFRESH, refreshToken)
            .putLong(KEY_EXPIRES_AT, System.currentTimeMillis() + expiresIn * 1000L)
            .apply()
        _authExpired.value = false
        bump()
    }

    override fun clearTokens() = clear()

    fun clear() {
        // Preserva apenas KEY_LAST_TENANT: identifica a oficina anterior para
        // limpar Room/fotos quando ela mudar, mesmo após sessão expirada.
        val editor = prefs.edit()
        prefs.all.keys.filter { it != KEY_LAST_TENANT }.forEach(editor::remove)
        editor.apply()
        _authExpired.value = true
        bump()
    }

    /** Expiração autêntica: descarta tokens E usuário, não apenas sinaliza. */
    override fun onAuthExpired() {
        clear()
    }

    private companion object {
        const val KEY_TOKEN = "access_token"
        const val KEY_REFRESH = "refresh_token"
        const val KEY_EXPIRES_AT = "expires_at"
        const val KEY_USER_ID = "user_id"
        const val KEY_USERNAME = "username"
        const val KEY_NAME = "name"
        const val KEY_ROLE = "role"
        const val KEY_ACTIVE = "active"
        const val KEY_MUST_CHANGE = "must_change"
        const val KEY_TENANT_ID = "tenant_id"
        const val KEY_TENANT_SLUG = "tenant_slug"
        const val KEY_TENANT_NAME = "tenant_nome"
        const val KEY_IS_PLATFORM = "is_platform"
        const val KEY_PERMISSIONS = "permissions"
        const val KEY_LAST_TENANT = "last_tenant"
    }
}
