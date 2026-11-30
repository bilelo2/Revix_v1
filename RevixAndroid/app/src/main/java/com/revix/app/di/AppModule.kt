package com.revix.app.di

import com.revix.app.BuildConfig
import com.revix.core.network.ApiConfig
import dagger.Module
import dagger.Provides
import dagger.hilt.InstallIn
import dagger.hilt.components.SingletonComponent
import javax.inject.Singleton

@Module
@InstallIn(SingletonComponent::class)
object AppModule {
    @Provides
    @Singleton
    fun apiConfig(): ApiConfig = object : ApiConfig {
        override val baseUrl: String = BuildConfig.API_BASE_URL
    }
}
