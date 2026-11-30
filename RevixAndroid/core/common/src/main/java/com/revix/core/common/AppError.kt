package com.revix.core.common

import java.io.IOException

/** Erros de domínio já normalizados para a camada de UI. */
sealed interface AppError {
    data class SessionExpired(val detail: String) : AppError
    data class Forbidden(val detail: String) : AppError
    data class Conflict(val detail: String) : AppError
    data class Validation(val detail: String) : AppError
    data class NotFound(val detail: String) : AppError
    data class Http(val code: Int, val detail: String) : AppError
    data class Offline(val detail: String) : AppError
    data class Unknown(val detail: String) : AppError
}

val AppError.message: String
    get() = when (this) {
        is AppError.SessionExpired -> detail.ifBlank { "Sessão encerrada. Entre novamente." }
        is AppError.Forbidden -> detail.ifBlank { "Acesso não autorizado." }
        is AppError.Conflict -> detail.ifBlank { "Conflito: a operação não foi aplicada." }
        is AppError.Validation -> detail.ifBlank { "Dados inválidos." }
        is AppError.NotFound -> detail.ifBlank { "Registro indisponível para seu acesso." }
        is AppError.Http -> detail.ifBlank { "Erro $code no servidor." }
        is AppError.Offline -> detail.ifBlank { "Sem conexão com a API." }
        is AppError.Unknown -> detail.ifBlank { "Falha inesperada." }
    }

/** Exceção carregando o erro já mapeado (lançada por safeApiCall). */
class AppException(val error: AppError) : RuntimeException(error.message)

fun Throwable.asAppError(): AppError = when (this) {
    is AppException -> error
    is IOException -> AppError.Offline(message ?: "")
    else -> AppError.Unknown(message ?: "")
}

inline fun <reified T> Result<T>.errorAsAppError(): AppError? =
    exceptionOrNull()?.asAppError()
