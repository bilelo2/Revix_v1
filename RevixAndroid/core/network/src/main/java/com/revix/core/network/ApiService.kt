package com.revix.core.network

import com.revix.core.model.ChangePasswordRequest
import com.revix.core.model.OrderItem
import com.revix.core.model.LoginRequest
import com.revix.core.model.LogoutRequest
import com.revix.core.model.OkResponse
import com.revix.core.model.OrdersPage
import com.revix.core.model.PhotoUploadResponse
import com.revix.core.model.RefreshRequest
import com.revix.core.model.TechnicalOrder
import com.revix.core.model.TokenPairResponse
import com.revix.core.model.WorkRequest
import okhttp3.MultipartBody
import retrofit2.http.Body
import retrofit2.http.DELETE
import retrofit2.http.GET
import retrofit2.http.Header
import retrofit2.http.Multipart
import retrofit2.http.POST
import retrofit2.http.PUT
import retrofit2.http.Part
import retrofit2.http.Path
import retrofit2.http.Query

interface ApiService {
    @POST("api/auth/login")
    suspend fun login(@Body body: LoginRequest): TokenPairResponse

    @POST("api/auth/refresh")
    suspend fun refresh(@Body body: RefreshRequest): TokenPairResponse

    @GET("api/auth/me")
    suspend fun me(): com.revix.core.model.AuthUser

    @POST("api/auth/logout")
    suspend fun logout(@Body body: LogoutRequest): OkResponse

    @POST("api/auth/password")
    suspend fun changePassword(@Body body: ChangePasswordRequest): OkResponse

    /** Contrato canonico: SEMPRE {items,total,limit,offset}. */
    @GET("api/orders")
    suspend fun orders(
        @Query("limit") limit: Int = 50,
        @Query("offset") offset: Int = 0,
        @Query("q") query: String? = null,
        @Query("status") status: String? = null,
    ): OrdersPage

    @GET("api/orders/{numero}")
    suspend fun order(@Path("numero") numero: String): OrderItem

    @GET("api/orders/{numero}/technical")
    suspend fun technical(@Path("numero") numero: String): TechnicalOrder

    @PUT("api/orders/{numero}/work")
    suspend fun updateWork(
        @Path("numero") numero: String,
        @Header("Idempotency-Key") idempotencyKey: String,
        @Body body: WorkRequest,
    ): OkResponse

    @Multipart
    @POST("api/orders/{numero}/photos")
    suspend fun uploadPhotos(
        @Path("numero") numero: String,
        @Part files: List<MultipartBody.Part>,
    ): PhotoUploadResponse

    @DELETE("api/orders/{numero}/photos/{arquivo}")
    suspend fun removePhoto(
        @Path("numero") numero: String,
        @Path("arquivo") arquivo: String,
    ): PhotoUploadResponse
}
