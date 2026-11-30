package com.revix.core.network

import com.google.gson.Gson
import com.google.gson.GsonBuilder
import com.revix.core.common.AppDispatchers
import com.revix.core.security.TokenProvider
import dagger.Module
import dagger.Provides
import dagger.hilt.InstallIn
import dagger.hilt.components.SingletonComponent
import okhttp3.OkHttpClient
import retrofit2.Retrofit
import retrofit2.converter.gson.GsonConverterFactory
import java.util.concurrent.TimeUnit
import javax.inject.Qualifier
import javax.inject.Singleton

@Qualifier
@Retention(AnnotationRetention.BINARY)
annotation class Unauthenticated

@Module
@InstallIn(SingletonComponent::class)
object NetworkModule {

    @Provides
    @Singleton
    fun provideGson(): Gson = GsonBuilder().create()

    @Provides
    @Singleton
    fun provideAuthInterceptor(tokens: TokenProvider): AuthInterceptor = AuthInterceptor(tokens)

    @Provides
    @Singleton
    fun provideAuthenticator(
        tokens: TokenProvider,
        @Unauthenticated api: ApiService,
        dispatchers: AppDispatchers,
    ): TokenAuthenticator = TokenAuthenticator(tokens, api, dispatchers)

    @Provides
    @Singleton
    fun provideOkHttpClient(
        authInterceptor: AuthInterceptor,
        authenticator: TokenAuthenticator,
    ): OkHttpClient = OkHttpClient.Builder()
        .connectTimeout(20, TimeUnit.SECONDS)
        .readTimeout(30, TimeUnit.SECONDS)
        .writeTimeout(30, TimeUnit.SECONDS)
        .addInterceptor(authInterceptor)
        .addInterceptor(IdempotencyKeyInterceptor())
        .authenticator(authenticator)
        .build()

    @Provides
    @Singleton
    fun provideRetrofit(config: ApiConfig, gson: Gson, client: OkHttpClient): Retrofit =
        Retrofit.Builder()
            .baseUrl(config.baseUrl)
            .client(client)
            .addConverterFactory(GsonConverterFactory.create(gson))
            .build()

    @Provides
    @Singleton
    fun provideApiService(retrofit: Retrofit): ApiService = retrofit.create(ApiService::class.java)

    /** Cliente sem interceptors: usado apenas para renovar o access token. */
    @Provides
    @Singleton
    @Unauthenticated
    fun provideUnauthenticatedClient(): OkHttpClient = OkHttpClient.Builder()
        .connectTimeout(20, TimeUnit.SECONDS)
        .readTimeout(30, TimeUnit.SECONDS)
        .build()

    @Provides
    @Singleton
    @Unauthenticated
    fun provideUnauthenticatedRetrofit(
        config: ApiConfig,
        gson: Gson,
        @Unauthenticated client: OkHttpClient,
    ): Retrofit = Retrofit.Builder()
        .baseUrl(config.baseUrl)
        .client(client)
        .addConverterFactory(GsonConverterFactory.create(gson))
        .build()

    @Provides
    @Singleton
    @Unauthenticated
    fun provideUnauthenticatedApi(@Unauthenticated retrofit: Retrofit): ApiService =
        retrofit.create(ApiService::class.java)
}
