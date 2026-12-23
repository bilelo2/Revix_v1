package com.revix.feature.office

import com.google.gson.Gson
import dagger.Module
import dagger.Provides
import dagger.hilt.InstallIn
import dagger.hilt.components.SingletonComponent
import okhttp3.ResponseBody
import retrofit2.Retrofit
import retrofit2.http.Body
import retrofit2.http.DELETE
import retrofit2.http.GET
import retrofit2.http.POST
import retrofit2.http.PUT
import retrofit2.http.Path
import retrofit2.http.Query
import javax.inject.Singleton

interface OfficeApi {
    @GET("api/checklist/catalogo")
    suspend fun catalogo(): Catalogo

    @GET("api/orders/{numero}/checklist")
    suspend fun checklist(@Path("numero") numero: String): ChecklistResposta

    @PUT("api/orders/{numero}/checklist")
    suspend fun salvarChecklist(@Path("numero") numero: String, @Body corpo: ChecklistCorpo): ChecklistSalvo

    @GET("api/orders/{numero}/print/{tipo}")
    suspend fun documento(@Path("numero") numero: String, @Path("tipo") tipo: String): ResponseBody

    @GET("api/orders/{numero}")
    suspend fun os(@Path("numero") numero: String): OsCompleta

    @GET("api/orders")
    suspend fun ordens(@Query("limit") limit: Int = 200, @Query("offset") offset: Int = 0): PaginaOs

    @POST("api/orders")
    suspend fun criarOs(@Body corpo: Map<String, @JvmSuppressWildcards Any>): OsCompleta

    @PUT("api/orders/{numero}")
    suspend fun alterarOs(@Path("numero") numero: String, @Body corpo: Map<String, @JvmSuppressWildcards Any>): OsCompleta

    @GET("api/finance/summary")
    suspend fun resumo(): ResumoResposta

    @GET("api/finance/entries")
    suspend fun lancamentos(): List<Lancamento>

    @POST("api/finance/entries")
    suspend fun lancar(@Body corpo: NovoLancamento): ResponseBody

    @DELETE("api/finance/entries/{id}")
    suspend fun excluirLancamento(@Path("id") id: Int): ResponseBody

    @GET("api/assinatura")
    suspend fun assinatura(): Assinatura

    @GET("api/suporte/conversas")
    suspend fun conversas(): List<Conversa>

    @GET("api/suporte/conversas/{id}")
    suspend fun conversa(@Path("id") id: Int): Conversa

    @POST("api/suporte/conversas")
    suspend fun abrirConversa(@Body corpo: NovaConversa): ResponseBody

    @POST("api/suporte/conversas/{id}/mensagens")
    suspend fun responderConversa(@Path("id") id: Int, @Body corpo: NovaMensagem): ResponseBody

    @GET("api/notificacoes")
    suspend fun avisos(): AvisosResposta

    @POST("api/notificacoes/{id}/lida")
    suspend fun avisoLido(@Path("id") id: Int): ResponseBody

    @POST("api/notificacoes/lidas")
    suspend fun avisosLidos(): ResponseBody

    @GET("api/estoque/itens")
    suspend fun estoqueItens(): List<EstoqueItem>

    @POST("api/estoque/movimentos")
    suspend fun estoqueMovimento(@Body corpo: NovoMovimento): ResponseBody

    @POST("api/estoque/notas")
    suspend fun estoqueNota(@Body corpo: NovaNota): ResponseBody

    @GET("api/finance/payments")
    suspend fun recebimentos(): List<Recebimento>

    @POST("api/finance/payments")
    suspend fun receber(@Body corpo: NovoRecebimento): ResponseBody

    @GET("api/finance/agenda")
    suspend fun contas(): List<Conta>

    @POST("api/finance/agenda")
    suspend fun criarConta(@Body corpo: NovaConta): ResponseBody

    @POST("api/finance/agenda/{id}/pay")
    suspend fun pagarConta(@Path("id") id: Int, @Body corpo: Baixa): ResponseBody

    @DELETE("api/finance/agenda/{id}")
    suspend fun excluirConta(@Path("id") id: Int): ResponseBody
}

@Module
@InstallIn(SingletonComponent::class)
object OfficeModule {
    @Provides
    @Singleton
    fun provideOfficeApi(retrofit: Retrofit): OfficeApi = retrofit.create(OfficeApi::class.java)
}
