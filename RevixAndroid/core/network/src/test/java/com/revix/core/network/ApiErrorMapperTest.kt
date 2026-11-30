package com.revix.core.network

import com.revix.core.common.AppError
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.ResponseBody.Companion.toResponseBody
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import retrofit2.HttpException
import retrofit2.Response

class ApiErrorMapperTest {

    private fun http(code: Int, json: String): HttpException = HttpException(
        Response.error<Any>(code, json.toResponseBody(JSON_TYPE.toMediaType())),
    )

    @Test
    fun maps_401_to_session_expired() {
        assertEquals(
            AppError.SessionExpired("Sessão encerrada. Entre novamente."),
            mapHttpError(http(401, """{"detail":"Sessão encerrada. Entre novamente."}""")),
        )
    }

    @Test
    fun maps_403_and_409_without_retry() {
        assertEquals(
            AppError.Forbidden("Acesso não autorizado."),
            mapHttpError(http(403, """{"detail":"Acesso não autorizado."}""")),
        )
        assertEquals(
            AppError.Conflict("Chave já usada com outro payload."),
            mapHttpError(http(409, """{"detail":"Chave já usada com outro payload."}""")),
        )
    }

    @Test
    fun maps_422_pydantic_detail_list_to_validation_message() {
        val body = """{"detail":[{"type":"value_error","loc":["body","versao"],"msg":"A OS mudou. Atualize a tela."}]}"""
        assertEquals(
            AppError.Validation("A OS mudou. Atualize a tela."),
            mapHttpError(http(422, body)),
        )
    }

    @Test
    fun maps_server_and_unknown_codes_to_http_error() {
        val error = mapHttpError(http(503, "backend fora do ar"))
        assertTrue(error is AppError.Http)
        assertEquals(503, (error as AppError.Http).code)
    }

    @Test
    fun maps_425_to_http_error_for_outbox_retry() {
        val error = mapHttpError(http(425, """{"detail":"Reserva expirada."}"""))
        assertTrue(error is AppError.Http)
        assertEquals(425, (error as AppError.Http).code)
        assertEquals("Reserva expirada.", error.detail)
    }

    @Test
    fun invalid_json_falls_back_to_raw_detail() {
        assertEquals(
            AppError.Validation("versao: inteiro esperado"),
            mapHttpError(http(422, """{"detail":"versao: inteiro esperado"}""")),
        )
    }

    private companion object {
        const val JSON_TYPE = "application/json"
    }
}
